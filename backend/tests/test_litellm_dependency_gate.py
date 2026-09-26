from __future__ import annotations

from pathlib import Path

from scripts.check_litellm_dependency_gate import (
    _dependency_report_checks,
    evaluate_dependency_gate,
)


def _write_project(tmp_path: Path, *, exact: bool) -> tuple[Path, Path]:
    specifier = "==1.102.1" if exact else ">=1.74,<2"
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        f'[project]\ndependencies = ["litellm{specifier}"]\n',
        encoding="utf-8",
    )
    lock = tmp_path / "uv.lock"
    lock.write_text(
        (
            '[[package]]\n'
            'name = "learning-agent-backend"\n\n'
            '[package.metadata]\n'
            f'requires-dist = [{{ name = "litellm", specifier = "{specifier}" }}]\n\n'
            '[[package]]\n'
            'name = "litellm"\n'
            'version = "1.102.1"\n'
        ),
        encoding="utf-8",
    )
    return pyproject, lock


def test_dependency_gate_passes_complete_local_evidence(tmp_path: Path) -> None:
    pyproject, lock = _write_project(tmp_path, exact=True)
    result = evaluate_dependency_gate(
        pyproject_path=pyproject,
        lock_path=lock,
        installed_version="1.102.1",
        license_file_present=True,
        package_size_bytes=10,
        available_tools={"pip-audit": True, "osv-scanner": True, "syft": True},
    )

    assert result["ready"] is True


def test_dependency_gate_fails_closed_for_missing_supply_chain_tools(tmp_path: Path) -> None:
    pyproject, lock = _write_project(tmp_path, exact=True)
    result = evaluate_dependency_gate(
        pyproject_path=pyproject,
        lock_path=lock,
        installed_version="1.102.1",
        license_file_present=True,
        package_size_bytes=10,
        available_tools={"pip-audit": False, "osv-scanner": False, "syft": False},
    )

    assert result["ready"] is False
    assert {check["name"] for check in result["checks"] if not check["passed"]} == {
        "tool_pip-audit",
        "tool_osv-scanner",
        "tool_syft",
    }


def test_dependency_gate_rejects_range_pin(tmp_path: Path) -> None:
    pyproject, lock = _write_project(tmp_path, exact=False)
    result = evaluate_dependency_gate(
        pyproject_path=pyproject,
        lock_path=lock,
        installed_version="1.102.1",
        license_file_present=True,
        package_size_bytes=10,
        available_tools={"pip-audit": True, "osv-scanner": True, "syft": True},
    )

    assert result["ready"] is False
    assert {"manifest_exact_pin", "lock_exact_pin"} <= {
        check["name"] for check in result["checks"] if not check["passed"]
    }


def _write_reports(tmp_path: Path, *, vulnerable: bool = False) -> Path:
    report_dir = tmp_path / "reports"
    report_dir.mkdir()
    (report_dir / "pip-audit.json").write_text(
        "[]" if not vulnerable else '[{"name":"litellm","vulns":["CVE"]}]',
        encoding="utf-8",
    )
    (report_dir / "osv-scanner.json").write_text(
        '{"results":[{"packages":[{"vulnerabilities":[]}]}]}',
        encoding="utf-8",
    )
    (report_dir / "sbom.json").write_text(
        '{"bomFormat":"CycloneDX","specVersion":"1.5","components":[{"name":"litellm"}]}',
        encoding="utf-8",
    )
    return report_dir


def test_dependency_gate_accepts_empty_osv_results(tmp_path: Path) -> None:
    report_dir = _write_reports(tmp_path)
    (report_dir / "osv-scanner.json").write_text('{"results":[]}', encoding="utf-8")

    assert _dependency_report_checks(report_dir)["osv_scanner_clean"] == (
        True,
        "vulnerabilities=0",
    )


def test_dependency_gate_accepts_clean_vulnerability_and_sbom_reports(tmp_path: Path) -> None:
    pyproject, lock = _write_project(tmp_path, exact=True)
    report_dir = _write_reports(tmp_path)
    result = evaluate_dependency_gate(
        pyproject_path=pyproject,
        lock_path=lock,
        installed_version="1.102.1",
        license_file_present=True,
        package_size_bytes=10,
        available_tools={"pip-audit": True, "osv-scanner": True, "syft": True},
        report_checks=_dependency_report_checks(report_dir),
        require_reports=True,
    )

    assert result["ready"] is True


def test_dependency_gate_rejects_vulnerability_report(tmp_path: Path) -> None:
    pyproject, lock = _write_project(tmp_path, exact=True)
    report_dir = _write_reports(tmp_path, vulnerable=True)
    result = evaluate_dependency_gate(
        pyproject_path=pyproject,
        lock_path=lock,
        installed_version="1.102.1",
        license_file_present=True,
        package_size_bytes=10,
        available_tools={"pip-audit": True, "osv-scanner": True, "syft": True},
        report_checks=_dependency_report_checks(report_dir),
        require_reports=True,
    )

    assert result["ready"] is False
    failed = {check["name"] for check in result["checks"] if not check["passed"]}
    assert failed == {"pip_audit_clean"}


def test_dependency_gate_requires_reports_when_requested(tmp_path: Path) -> None:
    pyproject, lock = _write_project(tmp_path, exact=True)
    result = evaluate_dependency_gate(
        pyproject_path=pyproject,
        lock_path=lock,
        installed_version="1.102.1",
        license_file_present=True,
        package_size_bytes=10,
        available_tools={"pip-audit": True, "osv-scanner": True, "syft": True},
        require_reports=True,
    )

    assert result["ready"] is False
    failed = {check["name"] for check in result["checks"] if not check["passed"]}
    assert {"pip_audit_clean", "osv_scanner_clean", "sbom_valid"} <= failed
