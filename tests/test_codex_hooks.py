"""Codex's hook payloads and decisions through OMGE's CLI."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

from omge import cli, hooks, server, store
from tests.conftest import make_repo, start


def run_hook(monkeypatch, capsys, repo, event, **data):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(
        {"session_id": "codex-session", "cwd": repo, **data})))
    assert cli.main(["hook", event, "--codex"]) == 0
    return capsys.readouterr().out


def test_codex_workflow_owns_the_graph_and_blocks_stop(workflows, repo, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
    run_hook(monkeypatch, capsys, repo, "session-start", source="startup")
    assert "wf_start" in run_hook(
        monkeypatch, capsys, repo, "user-prompt-submit", prompt="Implement the task")
    edit = {"tool_name": "apply_patch",
            "tool_input": {"command": "*** Begin Patch\n*** Add File: a.ok\n+x\n*** End Patch"}}
    blocked = json.loads(run_hook(monkeypatch, capsys, repo, "pre-tool-use", **edit))
    assert blocked["hookSpecificOutput"]["permissionDecision"] == "deny"

    tool = {"tool_name": "mcp__omge__wf_start",
            "tool_input": {"type": "demo", "dir": repo, "title": "Local work",
                           "params": {"name": "demo"}}}
    assert not run_hook(monkeypatch, capsys, repo, "pre-tool-use", **tool)
    output = server.wf_start(**tool["tool_input"])
    result = json.loads(run_hook(monkeypatch, capsys, repo, "post-tool-use", **tool,
                                 tool_response={"content": [{"type": "text", "text": output}]}))
    assert "task #1" in result["systemMessage"]
    assert store.owned(store.connect(), "codex-session")[0]["id"] == 1
    assert not run_hook(monkeypatch, capsys, repo, "pre-tool-use", **edit)

    result = json.loads(run_hook(monkeypatch, capsys, repo, "stop", stop_hook_active=False))
    assert result["decision"] == "block"
    assert result["reason"].startswith(hooks.CODEX_STOP_PREFIX)
    assert not run_hook(monkeypatch, capsys, repo, "user-prompt-submit", prompt=result["reason"])


def test_codex_patch_checks_all_paths_including_move_targets(repo, tmp_path, monkeypatch, capsys):
    run_hook(monkeypatch, capsys, repo, "session-start")
    path = tmp_path / "exempt" / "source"
    patch = f"*** Begin Patch\n*** Update File: {path}\n*** Move to: local\n*** End Patch"
    result = json.loads(run_hook(monkeypatch, capsys, repo, "pre-tool-use",
                                 tool_name="apply_patch", tool_input={"command": patch}))
    assert result["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_codex_subagent_stop_records_native_review(workflows, repo, monkeypatch, capsys):
    run_hook(monkeypatch, capsys, repo, "session-start")
    conn = store.connect()
    tid = start(repo, params={"name": "demo"})
    store.own(conn, "codex-session", store.get_task(conn, tid)["issue_url"])
    head = subprocess.check_output(["git", "-C", repo, "rev-parse", "HEAD"], text=True).strip()
    assert not run_hook(monkeypatch, capsys, repo, "subagent-stop",
                        agent_id="subagent-id", agent_type="reviewer",
                        last_assistant_message=f"Verdict: pass\nReviewed SHA: {head}\n")
    row = conn.execute("SELECT detail FROM event WHERE task = ? AND kind = 'review'", (tid,)).fetchone()
    assert json.loads(row[0]) == {"agent": "reviewer", "verdict": "pass", "sha": head, "head": head}


def test_worktree_launcher_scopes_even_a_broken_uv(repo, tmp_path):
    launcher = Path(__file__).resolve().parents[1] / "hooks" / "codex-worktree.sh"
    other = make_repo(tmp_path / "other")
    fake_uv = tmp_path / "uv"
    fake_uv.write_text("#!/bin/sh\nexit 7\n")
    fake_uv.chmod(0o700)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"}
    command = ["sh", str(launcher), repo, "stop"]
    outside = subprocess.run(command, cwd=other, env=env, capture_output=True, text=True)
    assert outside.returncode == 0
    assert not outside.stderr
    inside = subprocess.run(command, cwd=repo, env=env, capture_output=True, text=True)
    assert inside.returncode == 2
    assert "failed (exit 7)" in inside.stderr
