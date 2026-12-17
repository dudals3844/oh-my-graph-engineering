"""Translate Codex hook events to the shared workflow engine."""

import contextlib
import io
import json
import re
import sys

from . import hooks


def main(event: str, stdin: str) -> int:  # noqa: C901
    data = json.loads(stdin)
    inputs = [data]
    if event == "pre-tool-use" and hooks.WF_TOOL.match(data.get("tool_name", "")):
        return 0
    if event == "post-tool-use" and isinstance(data.get("tool_response"), dict):
        response = data["tool_response"]
        if response.get("isError") or response.get("is_error") or response.get("error"):
            return 0
    if event == "pre-tool-use" and data.get("tool_name") == "apply_patch":
        patch = data.get("tool_input", {}).get("command", "")
        paths = re.findall(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$", patch, re.M)
        inputs = [{**data, "tool_name": "Edit", "tool_input": {"file_path": path}}
                  for path in paths or [""]]
    for item in inputs:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            rc = hooks.main(event, json.dumps(item))
        text = output.getvalue()
        if event == "stop" and text:
            try:
                result = json.loads(text)
                specific = result.get("hookSpecificOutput", {})
                if specific.get("hookEventName") == "Stop":
                    text = json.dumps({"decision": "block", "reason": specific["additionalContext"]})
            except (ValueError, AttributeError):
                pass
        if text:
            print(text, end="" if text.endswith("\n") else "\n")
            if event == "pre-tool-use" and '"permissionDecision": "deny"' in text:
                break
        if rc:
            return rc
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.stdin.read()))
