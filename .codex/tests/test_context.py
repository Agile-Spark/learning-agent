import contextlib
import hashlib
import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from _workspace_temp import workspace_temporary_directory


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("check_context", ROOT / ".codex/scripts/check_context.py")
CONTEXT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CONTEXT)


class ContextBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temporary = workspace_temporary_directory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "contract.yaml"
        self.source.write_text("selected\nnot selected\n", encoding="utf-8")
        self.limits = CONTEXT.load_limits(ROOT)

    def packet(self, start=1, end=1):
        return {
            "stage": "实现", "task": "修改一个接口", "revision": "R1", "instructions": "仅修改分配接口。",
            "files": [{"path": "contract.yaml", "start": start, "end": end,
                       "sha256": hashlib.sha256(self.source.read_bytes()).hexdigest()}],
        }

    def test_emits_only_selected_lines(self):
        output, total = CONTEXT.validate_packet(self.root, self.packet(), self.limits)
        self.assertIn("selected\n", output)
        self.assertNotIn("not selected", output)
        self.assertLess(total, self.limits["packet_chars"])

    def test_stale_revision_rejected(self):
        packet = self.packet()
        self.source.write_text("changed\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "修订已变化"):
            CONTEXT.validate_packet(self.root, packet, self.limits)

    def working_packet(self):
        packet = self.packet()
        fragment = packet["files"][0]
        fragment.pop("sha256")
        fragment.update(source="working", fragment_sha256=hashlib.sha256(b"selected\n").hexdigest())
        return packet

    def test_working_packet_survives_unrelated_edit(self):
        packet = self.working_packet()
        self.source.write_text("selected\nother code changed\n", encoding="utf-8")
        output, _ = CONTEXT.validate_packet(self.root, packet, self.limits)
        self.assertIn("selected", output)

    def test_working_packet_rejects_changed_selection(self):
        packet = self.working_packet()
        self.source.write_text("changed\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "工作片段已变化"):
            CONTEXT.validate_packet(self.root, packet, self.limits)

    def test_packet_hash_modes_cannot_be_mixed(self):
        packet = self.working_packet()
        packet["files"][0]["sha256"] = "a" * 64
        with self.assertRaisesRegex(ValueError, "不能混用"):
            CONTEXT.validate_packet(self.root, packet, self.limits)

    def test_working_packet_preserves_crlf_hash(self):
        self.source.write_bytes(b"selected\r\nother\r\n")
        packet = self.working_packet()
        packet["files"][0]["fragment_sha256"] = hashlib.sha256(b"selected\r\n").hexdigest()
        CONTEXT.validate_packet(self.root, packet, self.limits)

    def test_malformed_stage_rejected_without_traceback(self):
        for stage in [[], {}, None, 1, "需求评审"]:
            packet = self.packet()
            packet["stage"] = stage
            with self.subTest(stage=stage), self.assertRaisesRegex(ValueError, "阶段无效"):
                CONTEXT.validate_packet(self.root, packet, self.limits)

    def test_duplicate_and_alias_ranges_rejected(self):
        packet = self.packet()
        packet["files"].append(dict(packet["files"][0], path="./contract.yaml"))
        with self.assertRaisesRegex(ValueError, "重叠"):
            CONTEXT.validate_packet(self.root, packet, self.limits)

    def test_invalid_ranges_rejected(self):
        for start, end in [(0, 1), (2, 1), (1, 99), (True, 1)]:
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                CONTEXT.validate_packet(self.root, self.packet(start, end), self.limits)

    def test_paths_cannot_escape_repository(self):
        packet = self.packet()
        packet["files"][0]["path"] = "../outside"
        with self.assertRaisesRegex(ValueError, "越出仓库"):
            CONTEXT.validate_packet(self.root, packet, self.limits)

    def test_long_single_line_and_fragment_rejected(self):
        self.source.write_text("字" * 7000, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "单片段"):
            CONTEXT.validate_packet(self.root, self.packet(), self.limits)
        with self.assertRaises(ValueError):
            CONTEXT.check_card(self.source, "handoff", self.limits)

    def test_total_budget_rejected(self):
        self.source.write_text("text\n" * 1200, encoding="utf-8")
        packet = self.packet(1, 1200)
        for number in range(2):
            extra = self.root / f"source-{number}.txt"
            extra.write_bytes(self.source.read_bytes())
            packet["files"].append(dict(packet["files"][0], path=extra.name))
        with self.assertRaisesRegex(ValueError, "总字符数"):
            CONTEXT.validate_packet(self.root, packet, self.limits)

    def test_metadata_and_file_count_are_bounded(self):
        packet = self.packet()
        packet["instructions"] = "x" * 16001
        with self.assertRaises(ValueError):
            CONTEXT.validate_packet(self.root, packet, self.limits)
        packet = self.packet()
        packet["files"] *= 9
        with self.assertRaises(ValueError):
            CONTEXT.validate_packet(self.root, packet, self.limits)

    def test_handoff_line_limit(self):
        self.source.write_text("x\n" * 41, encoding="utf-8")
        with self.assertRaises(ValueError):
            CONTEXT.check_card(self.source, "handoff", self.limits)

    def test_error_output_is_bounded_and_never_emits_partial_packet(self):
        packet = self.packet()
        packet["files"][0]["path"] = "x" * 3000
        manifest = self.root / "packet.json"
        manifest.write_text(json.dumps(packet), encoding="utf-8")
        output, errors = io.StringIO(), io.StringIO()
        with patch("sys.argv", ["check_context", "--packet", str(manifest), "--emit"]):
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                self.assertEqual(CONTEXT.main(), 1)
        self.assertEqual(output.getvalue(), "")
        self.assertLessEqual(len(errors.getvalue()), self.limits["tool_output_chars"])

    def test_repository_bootstrap_and_templates_fit(self):
        CONTEXT.check_static(ROOT, self.limits)


if __name__ == "__main__":
    unittest.main()
