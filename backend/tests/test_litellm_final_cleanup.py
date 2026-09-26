from __future__ import annotations

from pathlib import Path

from scripts.check_litellm_final_cleanup import scan_cleanup


def test_final_cleanup_fails_when_legacy_marker_remains(tmp_path: Path) -> None:
    (tmp_path / "backend/app").mkdir(parents=True)
    legacy_marker = "OpenAICompatible" + "ModelGateway"
    (tmp_path / "backend/app/legacy.py").write_text(
        legacy_marker + "\n", encoding="utf-8"
    )

    findings = scan_cleanup(tmp_path, (Path("backend/app"),))

    assert [(finding.path, finding.line, finding.marker) for finding in findings] == [
        ("backend/app/legacy.py", 1, legacy_marker)
    ]


def test_final_cleanup_passes_for_litellm_only_tree(tmp_path: Path) -> None:
    (tmp_path / "backend/app").mkdir(parents=True)
    (tmp_path / "backend/app/transport.py").write_text(
        "class LiteLLMTransport: pass\n", encoding="utf-8"
    )

    assert scan_cleanup(tmp_path, (Path("backend/app"),)) == ()
