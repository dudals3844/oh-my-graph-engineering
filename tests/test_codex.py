import json
import os
from pathlib import Path
import subprocess

from omge import codex


def test_patch_checks_every_target(monkeypatch, capsys):
    seen = []

    def main(event, stdin):
        data = json.loads(stdin)
        seen.append(data["tool_input"]["file_path"])
        if data["tool_input"]["file_path"] == "second":
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "blocked"}}))
        return 0

    monkeypatch.setattr(codex.hooks, "main", main)
    codex.main("pre-tool-use", json.dumps({"tool_name": "apply_patch", "tool_input": {"command": "*** Begin Patch\n*** Update File: first\n*** Move to: second\n@@\n-a\n+b\n*** Delete File: third\n*** End Patch"}}))
    assert seen == ["first", "second"]
    assert json.loads(capsys.readouterr().out)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_stop_translates_block(monkeypatch, capsys):
    def main(event, stdin):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "Stop", "additionalContext": "unfinished"}}))
        return 0

    monkeypatch.setattr(codex.hooks, "main", main)
    codex.main("stop", "{}")
    assert json.loads(capsys.readouterr().out) == {"decision": "block", "reason": "unfinished"}


def test_failed_mcp_response_never_grants(monkeypatch):
    def fail(*args):
        raise AssertionError("failed MCP response must not reach the engine")

    monkeypatch.setattr(codex.hooks, "main", fail)
    assert codex.main("post-tool-use", json.dumps({"tool_name": "mcp__wf__wf_start", "tool_response": {"isError": True}})) == 0


def test_pre_mcp_does_not_grant_ownership(monkeypatch):
    def fail(*args):
        raise AssertionError("ownership is granted only after success")

    monkeypatch.setattr(codex.hooks, "main", fail)
    assert codex.main("pre-tool-use", json.dumps({"tool_name": "mcp__wf__wf_start"})) == 0


def test_stop_hook_blocks_on_uv_failure(tmp_path):
    uv = tmp_path / "uv"
    uv.write_text("#!/bin/sh\nexit 1\n")
    uv.chmod(0o755)
    config = json.loads((Path(__file__).parents[1] / "hooks" / "codex.json").read_text())
    command = config["hooks"]["Stop"][0]["hooks"][0]["command"]
    result = subprocess.run(command, shell=True, capture_output=True, text=True,
                            env={**os.environ, "PATH": str(tmp_path), "PLUGIN_ROOT": str(tmp_path)})
    assert result.returncode == 2
    assert "blocking stop" in result.stderr
