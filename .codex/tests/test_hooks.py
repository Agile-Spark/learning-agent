import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from _workspace_temp import workspace_temporary_directory


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".codex/hooks"))
import hook_state

SPEC = importlib.util.spec_from_file_location("codex_stop", ROOT / ".codex/hooks/stop.py")
STOP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(STOP)


class HookProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temporary = workspace_temporary_directory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Hook Test")
        self.write(".gitignore", ".local/\n__pycache__/\n")
        self.write("backend/app.py", "original")
        self.write("frontend/page.tsx", "original")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.payload = {"session_id": "session-one"}
        self.calls = []
        self.code = 0

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    def run_scope(self, root, scope, directory):
        self.calls.append(scope)
        return self.code, "bash .codex/hooks/quality-gate.sh {}；退出码={}；日志=.local/codex/test.log".format(scope, self.code)

    def invoke(self, active=False):
        output = io.StringIO()
        payload = dict(self.payload, stop_hook_active=active)
        with patch("sys.stdin", io.StringIO(json.dumps(payload))):
            with patch.object(hook_state, "ROOT", self.root), patch.object(hook_state, "run_scope", self.run_scope), patch.object(hook_state, "safe_validation_input", return_value=None):
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
                    STOP.main()
        return json.loads(output.getvalue())

    def test_chat_with_existing_dirty_files_does_not_run_business_checks(self):
        self.write("backend/app.py", "existing dirty")
        self.write("frontend/new.tsx", "existing untracked")
        hook_state.start(self.root, self.payload)
        self.write("docs/initiatives/MVP-1.0/product.md", "discussion")
        self.assertEqual(self.invoke(), {})
        self.assertEqual(self.calls, [])

    def test_existing_dirty_file_edited_again_and_reverted(self):
        self.write("backend/app.py", "existing dirty")
        hook_state.start(self.root, self.payload)
        self.write("backend/app.py", "new edit")
        self.invoke()
        self.write("backend/app.py", "original")
        self.invoke()
        self.assertEqual(self.calls, ["backend", "backend"])

    def test_scopes_new_renamed_deleted_and_team(self):
        hook_state.start(self.root, self.payload)
        (self.root / "frontend/page.tsx").rename(self.root / "frontend/renamed.tsx")
        self.invoke()
        (self.root / "backend/app.py").unlink()
        self.invoke()
        self.write(".codex/rules/new.md", "rule")
        self.invoke()
        self.write("docs/initiatives/_template/STATUS.md", "template")
        self.invoke()
        self.assertEqual(self.calls, ["frontend", "backend", "team", "team"])

    def test_business_markdown_team_instructions_and_shared_config(self):
        hook_state.start(self.root, self.payload)
        self.write("backend/README.md", "documentation")
        self.write("frontend/README.md", "documentation")
        self.assertEqual(self.invoke(), {})
        self.write("backend/AGENTS.md", "instruction")
        self.write("frontend/AGENTS.md", "instruction")
        self.invoke()
        self.write("docker-compose.yml", "services: {}")
        self.invoke()
        self.assertEqual(self.calls, ["team", "backend", "frontend"])

    def test_failure_once_then_unchanged_failure_persists_across_other_success(self):
        hook_state.start(self.root, self.payload)
        self.write("backend/app.py", "change")
        self.code = 1
        self.assertEqual(self.invoke()["decision"], "block")
        response = self.invoke()
        self.assertNotIn("decision", response)
        self.assertIn("未通过", response["systemMessage"])
        self.assertEqual(self.calls, ["backend"])
        self.write("frontend/page.tsx", "change")
        self.code = 0
        self.assertIn("未通过", self.invoke()["systemMessage"])
        self.write("backend/app.py", "fixed")
        self.assertNotIn("未通过", self.invoke()["systemMessage"])
        self.assertEqual(self.invoke(), {})

    def test_active_continuation_never_blocks_again(self):
        hook_state.start(self.root, self.payload)
        self.write("frontend/page.tsx", "change")
        self.code = 1
        self.assertNotIn("decision", self.invoke(active=True))

    def test_missing_session_id_is_not_success(self):
        self.payload = {}
        self.assertEqual(self.invoke()["decision"], "block")
        self.assertIn("未完成", self.invoke(active=True)["systemMessage"])
        self.assertEqual(self.calls, [])

    def test_resume_without_baseline_cannot_silently_accept_existing_changes(self):
        self.write("backend/app.py", "existing dirty")
        hook_state.start(self.root, dict(self.payload, source="compact"))
        self.assertFalse(hook_state.state_path(self.root, self.payload).exists())
        self.assertIn("基线缺失", self.invoke()["systemMessage"])
        self.assertEqual(self.calls, ["backend"])

    def test_successful_check_does_not_accept_concurrent_edits(self):
        hook_state.start(self.root, self.payload)
        self.write("backend/app.py", "before check")

        def edit_during_check(root, scope, directory):
            self.write("backend/app.py", "during check")
            return 0, "command; exit_code=0; log=.local/codex/test.log"

        with patch.object(hook_state, "run_scope", edit_during_check):
            hook_state.stop(self.root, self.payload)
        self.invoke()
        self.assertEqual(self.calls, ["backend"])

    def test_session_isolation_resume_and_compact_preserve_baseline(self):
        hook_state.start(self.root, self.payload)
        self.write("backend/app.py", "new edit")
        other = {"session_id": "session-two"}
        hook_state.start(self.root, other)
        for source in ("resume", "compact", "startup"):
            hook_state.start(self.root, dict(self.payload, source=source))
        self.invoke()
        self.assertEqual(self.calls, ["backend"])
        self.payload = other
        self.assertEqual(self.invoke(), {})
        self.assertEqual(self.calls, ["backend"])

    def test_missing_or_corrupt_state_checks_related_dirty_files(self):
        self.write("frontend/page.tsx", "dirty")
        response = self.invoke()
        self.assertIn("基线缺失或损坏", response["systemMessage"])
        path = hook_state.state_path(self.root, self.payload)
        path.write_text("[]")
        hook_state.start(self.root, dict(self.payload, source="resume"))
        self.invoke()
        self.assertEqual(self.calls, ["frontend", "frontend"])

    def test_git_failure_does_not_claim_success_or_erase_baseline(self):
        hook_state.start(self.root, self.payload)
        with patch.object(hook_state, "git", side_effect=RuntimeError("secret detail")):
            self.assertEqual(self.invoke()["decision"], "block")
            response = self.invoke()
            self.assertNotIn("decision", response)
            self.assertNotIn("secret detail", json.dumps(response))
        self.write("backend/app.py", "change after recovery")
        self.invoke()
        self.assertEqual(self.calls, ["backend"])

    def test_missing_bash_and_timeout_are_bounded_and_logged(self):
        directory = self.root / ".local/codex"
        directory.mkdir(parents=True)
        for error, expected in [(FileNotFoundError("secret"), 127), (subprocess.TimeoutExpired("secret", 270), 124)]:
            with patch.object(hook_state.subprocess, "run", side_effect=error):
                code, summary = hook_state.run_scope(self.root, "team", directory)
            self.assertEqual(code, expected)
            self.assertIn(".local/codex/", summary)
            self.assertNotIn("secret", summary)
        for log in directory.glob("*.log"):
            self.assertNotIn("secret", log.read_text())

    def test_long_tool_diagnostics_stay_in_local_log(self):
        directory = self.root / ".local/codex"
        directory.mkdir(parents=True)
        diagnostic = b"test diagnostic\n" * 10000

        def command(*args, **kwargs):
            kwargs["stdout"].write(diagnostic)
            return subprocess.CompletedProcess(args[0], 1)

        with patch.object(hook_state.subprocess, "run", side_effect=command):
            code, summary = hook_state.run_scope(self.root, "team", directory)
        self.assertEqual(code, 1)
        self.assertLess(len(summary), 300)
        self.assertNotIn("test diagnostic", summary)
        log = next(directory.glob("*.log"))
        self.assertTrue(log.read_bytes().startswith(diagnostic))

    def test_session_context_from_subdirectory(self):
        result = subprocess.run(
            [os.sys.executable, str(ROOT / ".codex/hooks/session-start.py")],
            cwd=self.root / "backend", input="{}", capture_output=True, text=True, check=True,
        )
        response = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(response["hookEventName"], "SessionStart")
        self.assertIn("轻量任务只读相关路径", response["additionalContext"])
        self.assertIn("按需使用 IMPACT/packet", response["additionalContext"])
        self.assertLessEqual(len(response["additionalContext"]), 200)


class QualityScriptTests(unittest.TestCase):
    def setUp(self):
        self.temporary = workspace_temporary_directory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        shutil.copytree(ROOT / ".codex/hooks", self.root / ".codex/hooks")
        (self.root / "backend/app").mkdir(parents=True)
        (self.root / "backend/app/main.py").touch()
        (self.root / "backend/pyproject.toml").write_text("[tool.importlinter]\n")
        (self.root / "frontend").mkdir()
        (self.root / "frontend/package.json").write_text('{"scripts":{"lint":"lint"}}')
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "calls"
        self.env = dict(os.environ, PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}", CHECK_LOG=str(self.log), CODEX_PYTHON=str(self.bin / "python3"))
        self.tool("uv", 'echo "uv:$PWD:$*" >> "$CHECK_LOG"\nexit "${UV_EXIT:-0}"')
        self.tool("yarn", 'if [ "$1" = "--version" ]; then echo 4.9.0; exit 0; fi\necho "yarn:$PWD:$*" >> "$CHECK_LOG"')
        self.tool("node", 'test "$3" = lint')
        self.tool("python3", 'echo "python:$*" >> "$CHECK_LOG"')

    def tool(self, name, body):
        target = self.bin / name
        target.write_text("#!/usr/bin/env bash\n" + body + "\n")
        target.chmod(0o755)

    def run_gate(self, *scopes):
        return subprocess.run(
            ["bash", str(self.root / ".codex/hooks/quality-gate.sh"), *scopes],
            cwd=self.root / "frontend", env=self.env, capture_output=True, text=True,
        )

    def test_correct_roots_and_commands(self):
        self.assertEqual(self.run_gate().returncode, 0)
        calls = self.log.read_text()
        for command in ["ruff check .", "mypy .", "lint-imports", "pytest"]:
            self.assertIn(f"uv:{self.root}/backend:run {command}", calls)
        self.assertIn(f"yarn:{self.root}/frontend:lint", calls)
        self.assertIn("python:.codex/scripts/check_context.py --static", calls)

    def test_explicit_scope_and_invalid_scope(self):
        self.assertEqual(self.run_gate("team").returncode, 0)
        calls = self.log.read_text()
        self.assertNotIn("uv:", calls)
        self.assertNotIn("yarn:", calls)
        self.assertIn("unittest discover", calls)
        self.assertEqual(self.run_gate("invalid").returncode, 2)

    def test_backend_failure_propagates_and_frontend_still_runs(self):
        self.env["UV_EXIT"] = "1"
        self.assertNotEqual(self.run_gate().returncode, 0)
        self.assertIn("yarn:", self.log.read_text())

    def test_foreign_lock_rejected(self):
        (self.root / "frontend/package-lock.json").write_text("{}")
        self.assertNotEqual(self.run_gate().returncode, 0)

    def test_old_yarn_rejected(self):
        self.tool("yarn", "echo 1.22.0")
        self.assertNotEqual(self.run_gate().returncode, 0)


if __name__ == "__main__":
    unittest.main()
