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


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temporary = workspace_temporary_directory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, capture_output=True)
        self.write(".gitignore", ".local/\nfrontend/node_modules/\n")
        self.write("backend/app.py", "before")
        self.write("frontend/page.tsx", "before")
        self.runner = patch.object(hook_state, "run_scope", return_value=(0, "command；退出码=0；日志=.local/codex/test.log")).start()
        self.addCleanup(patch.stopall)

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    def run_quality(self, scope="team", force=False):
        return hook_state.run_quality(self.root, scope, force)

    def test_same_input_reused_and_force_runs(self):
        self.run_quality()
        self.assertIn("复用", self.run_quality()[1])
        self.assertEqual(self.runner.call_count, 1)
        self.run_quality(force=True)
        self.assertEqual(self.runner.call_count, 2)

    def test_source_change_and_other_scope_isolation(self):
        self.run_quality()
        self.write("frontend/page.tsx", "unrelated")
        self.assertIn("复用", self.run_quality()[1])
        self.write(".codex/hooks/quality-gate.sh", "changed")
        self.run_quality()
        self.assertEqual(self.runner.call_count, 2)

    def test_environment_change_and_no_plaintext_secret(self):
        self.run_quality()
        with patch.dict(os.environ, {"RECEIPT_TEST_SECRET": "never-store-this-secret"}):
            self.run_quality()
            self.assertIn("复用", self.run_quality()[1])
        self.assertEqual(self.runner.call_count, 2)
        self.assertNotIn("never-store-this-secret", (self.root / ".local/codex/receipt-team.json").read_text())

    def test_expired_or_future_receipt_is_not_reused(self):
        for offset in (-hook_state.RECEIPT_TTL - 1, 60):
            with patch.object(hook_state.time, "time", return_value=10000):
                self.run_quality(force=True)
            with patch.object(hook_state.time, "time", return_value=10000 - offset):
                self.run_quality()
        self.assertEqual(self.runner.call_count, 4)

    def test_change_during_check_is_not_reusable(self):
        def mutate(*args):
            self.write(".codex/new.md", "changed")
            return 0, "command；退出码=0；日志=.local/codex/test.log"
        self.runner.side_effect = mutate
        self.assertIn("不缓存", self.run_quality()[1])
        self.assertIsNone(hook_state.matching_receipt(self.root, "team"))
        self.runner.side_effect = None
        self.run_quality()
        self.assertEqual(self.runner.call_count, 2)

    def test_failure_not_reused_and_later_success_clears_stop_failure(self):
        payload = {"session_id": "receipt-test"}
        hook_state.start(self.root, payload)
        self.write(".codex/new.md", "new")
        self.runner.return_value = (1, "failed")
        self.assertEqual(hook_state.stop(self.root, payload)["decision"], "block")
        self.run_quality()
        self.assertEqual(self.runner.call_count, 2)
        self.runner.return_value = (0, "success")
        self.run_quality()
        self.assertIn("清除旧失败", hook_state.stop(self.root, payload)["systemMessage"])
        self.assertEqual(self.runner.call_count, 3)
        self.assertEqual(hook_state.read_state(hook_state.state_path(self.root, payload))["failures"], {})

    def test_developer_success_is_reused_by_stop(self):
        payload = {"session_id": "receipt-test"}
        hook_state.start(self.root, payload)
        self.write(".codex/new.md", "new")
        self.run_quality()
        self.assertIn("复用", hook_state.stop(self.root, payload)["systemMessage"])
        self.assertEqual(self.runner.call_count, 1)

    def test_unprovable_or_corrupt_receipt_runs_again(self):
        with patch.object(hook_state, "safe_validation_input", return_value=None):
            self.run_quality()
            self.run_quality()
        self.write(".local/codex/receipt-team.json", "[]")
        self.run_quality()
        self.assertEqual(self.runner.call_count, 3)

    def test_malformed_receipt_metadata_is_rejected(self):
        self.run_quality()
        path = self.root / ".local/codex/receipt-team.json"
        original = json.loads(path.read_text())
        for changes in ({"summary": None}, {"summary": "oversized" * 1000}, {"finished": float("nan")}, {"finished": float("inf")}, {"finished": 10 ** 1000}, {"finished": True}, {"finished": "now"}):
            path.write_text(json.dumps(dict(original, **changes)))
            self.assertIsNone(hook_state.matching_receipt(self.root, "team"))

    def test_backend_dependency_and_lock_fingerprints(self):
        with patch.object(hook_state.shutil, "which", return_value=None):
            self.run_quality("backend")
            self.write("frontend/page.tsx", "unrelated")
            self.assertIn("复用", self.run_quality("backend")[1])
            self.write("backend/uv.lock", "new lock")
            self.run_quality("backend")
            self.write("backend/.venv/lib/installed", "package")
            self.run_quality("backend")
        self.assertEqual(self.runner.call_count, 3)

    def test_frontend_build_cache_does_not_invalidate_dependency_fingerprint(self):
        with patch.object(hook_state.shutil, "which", return_value=None):
            self.write("frontend/node_modules/package/index.js", "installed")
            self.run_quality("frontend")
            self.write("frontend/node_modules/.vite/vitest/results.json", "{}")
            self.write("frontend/node_modules/.vite-temp/runtime.js", "generated")
            self.assertIn("复用", self.run_quality("frontend")[1])
            self.write("frontend/node_modules/package/index.js", "changed")
            self.run_quality("frontend")
        self.assertEqual(self.runner.call_count, 2)

    def test_environment_changes_during_check(self):
        original = hook_state.validation_input(self.root, "team")
        changed = dict(original, environment="changed")
        with patch.object(hook_state, "safe_validation_input", side_effect=[original, changed]):
            self.assertIn("不缓存", self.run_quality()[1])
        receipt = json.loads((self.root / ".local/codex/receipt-team.json").read_text())
        self.assertNotEqual(receipt["before"], receipt["after"])

    def test_tool_version_change_invalidates_receipt(self):
        first = subprocess.CompletedProcess([], 0, b"version-one", b"")
        second = subprocess.CompletedProcess([], 0, b"version-two", b"")
        with patch.object(hook_state, "git", return_value=b""), patch.object(hook_state.shutil, "which", return_value=sys.executable):
            with patch.object(hook_state.subprocess, "run", return_value=first):
                self.run_quality()
                self.assertIn("复用", self.run_quality()[1])
            with patch.object(hook_state.subprocess, "run", return_value=second):
                self.run_quality()
        self.assertEqual(self.runner.call_count, 2)

    def test_cli_calls_raw_gate_without_recursion(self):
        for relative in (".codex/hooks/hook_state.py", ".codex/scripts/run_quality.py"):
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, target)
        self.write(".codex/hooks/quality-gate.sh", 'mkdir -p .local/codex\nprintf "%s\\n" "$1" >> .local/codex/calls\n')
        command = [sys.executable, str(self.root / ".codex/scripts/run_quality.py"), "team"]
        first = subprocess.run(command, cwd=self.root, capture_output=True, text=True)
        second = subprocess.run(command, cwd=self.root, capture_output=True, text=True)
        forced = subprocess.run(command + ["--force"], cwd=self.root, capture_output=True, text=True)
        self.assertEqual([first.returncode, second.returncode, forced.returncode], [0, 0, 0])
        self.assertIn("复用", second.stdout)
        self.assertEqual((self.root / ".local/codex/calls").read_text().splitlines(), ["team", "team"])


if __name__ == "__main__":
    unittest.main()
