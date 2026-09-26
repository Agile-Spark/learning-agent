"""Check LiteLLM dependency evidence without contacting external services."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tomllib
from collections.abc import Mapping
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from typing import Any

REQUIRED_TOOLS = ("pip-audit", "osv-scanner", "syft")


def evaluate_dependency_gate(
    *,
    pyproject_path: Path,
    lock_path: Path,
    installed_version: str | None,
    license_file_present: bool,
    package_size_bytes: int | None,
    available_tools: dict[str, bool],
    report_checks: Mapping[str, tuple[bool, str]] | None = None,
    require_reports: bool = False,
) -> dict[str, Any]:
    pyproject = _load_toml(pyproject_path)
    lock = _load_toml(lock_path)
    expected = _litellm_specifier(pyproject)
    locked = _root_litellm_specifier(lock)
    locked_version = _locked_package_version(lock)
    checks = [
        {
            "name": "manifest_exact_pin",
            "passed": expected == "==1.102.1",
            "reason": expected or "missing",
        },
        {
            "name": "lock_exact_pin",
            "passed": locked == "==1.102.1",
            "reason": locked or "missing",
        },
        {
            "name": "lock_package_version",
            "passed": locked_version == "1.102.1",
            "reason": locked_version or "missing",
        },
        {
            "name": "installed_version",
            "passed": installed_version == "1.102.1",
            "reason": installed_version or "not-installed",
        },
        {
            "name": "license_file",
            "passed": license_file_present,
            "reason": "found" if license_file_present else "missing",
        },
        {
            "name": "package_size",
            "passed": package_size_bytes is not None and package_size_bytes > 0,
            "reason": package_size_bytes if package_size_bytes is not None else "unknown",
        },
    ]
    for tool in REQUIRED_TOOLS:
        checks.append(
            {
                "name": f"tool_{tool}",
                "passed": bool(available_tools.get(tool)),
                "reason": "available" if available_tools.get(tool) else "missing",
            }
        )
    if report_checks is not None:
        for name in ("pip_audit_clean", "osv_scanner_clean", "sbom_valid"):
            passed, reason = report_checks.get(name, (False, "missing"))
            checks.append({"name": name, "passed": passed, "reason": reason})
    elif require_reports:
        for name in ("pip_audit_clean", "osv_scanner_clean", "sbom_valid"):
            checks.append(
                {
                    "name": name,
                    "passed": False,
                    "reason": "report directory is required",
                }
            )
    return {
        "ready": all(bool(check["passed"]) for check in checks),
        "package": "litellm",
        "expected_version": "1.102.1",
        "installed_version": installed_version,
        "package_size_bytes": package_size_bytes,
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pyproject", type=Path, default=Path("pyproject.toml"))
    parser.add_argument("--lock", type=Path, default=Path("uv.lock"))
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        help="directory containing pip-audit.json, osv-scanner.json and sbom.json",
    )
    parser.add_argument(
        "--require-reports",
        action="store_true",
        help="fail unless normalized vulnerability and SBOM reports are present",
    )
    args = parser.parse_args(argv)
    installed_version, license_file_present, package_size_bytes = _installed_evidence()
    result = evaluate_dependency_gate(
        pyproject_path=args.pyproject,
        lock_path=args.lock,
        installed_version=installed_version,
        license_file_present=license_file_present,
        package_size_bytes=package_size_bytes,
        available_tools={tool: shutil.which(tool) is not None for tool in REQUIRED_TOOLS},
        report_checks=(
            _dependency_report_checks(args.evidence_dir)
            if args.evidence_dir is not None
            else None
        ),
        require_reports=args.require_reports,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ready"] else 1


def _load_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"cannot read TOML: {path.name}") from exc


def _litellm_specifier(pyproject: dict[str, Any]) -> str | None:
    dependencies = pyproject.get("project", {}).get("dependencies", [])
    for dependency in dependencies:
        if isinstance(dependency, str) and dependency.lower().startswith("litellm"):
            return dependency[len("litellm") :]
    return None


def _root_litellm_specifier(lock: dict[str, Any]) -> str | None:
    for package in lock.get("package", []):
        if package.get("name") != "learning-agent-backend":
            continue
        for requirement in package.get("metadata", {}).get("requires-dist", []):
            if requirement.get("name") == "litellm":
                specifier = requirement.get("specifier")
                return str(specifier) if isinstance(specifier, str) else None
    return None


def _locked_package_version(lock: dict[str, Any]) -> str | None:
    for package in lock.get("package", []):
        if package.get("name") == "litellm":
            version = package.get("version")
            return str(version) if isinstance(version, str) else None
    return None


def _installed_evidence() -> tuple[str | None, bool, int | None]:
    try:
        dist = distribution("litellm")
    except PackageNotFoundError:
        return None, False, None
    files = tuple(dist.files or ())
    license_files = [path for path in files if "license" in str(path).lower()]
    size = 0
    for path in files:
        try:
            resolved = Path(str(dist.locate_file(path)))
            if resolved.is_file():
                size += resolved.stat().st_size
        except OSError:
            continue
    return dist.version, bool(license_files), size


def _dependency_report_checks(report_dir: Path) -> dict[str, tuple[bool, str]]:
    return {
        "pip_audit_clean": _pip_audit_check(report_dir / "pip-audit.json"),
        "osv_scanner_clean": _osv_scanner_check(report_dir / "osv-scanner.json"),
        "sbom_valid": _sbom_check(report_dir / "sbom.json"),
    }


def _read_json_report(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, TypeError, ValueError, json.JSONDecodeError):
        return None


def _pip_audit_check(path: Path) -> tuple[bool, str]:
    payload = _read_json_report(path)
    if isinstance(payload, list):
        return (not payload, f"vulnerabilities={len(payload)}")
    if isinstance(payload, dict) and isinstance(payload.get("vulnerabilities"), list):
        vulnerabilities = payload["vulnerabilities"]
        return (not vulnerabilities, f"vulnerabilities={len(vulnerabilities)}")
    return False, "invalid pip-audit report"


def _osv_scanner_check(path: Path) -> tuple[bool, str]:
    payload = _read_json_report(path)
    if not isinstance(payload, dict):
        return False, "invalid osv-scanner report"
    vulnerability_count = _count_named_lists(payload, {"vulnerabilities", "findings"})
    if vulnerability_count is None:
        if payload.get("results") == []:
            return True, "vulnerabilities=0"
        return False, "invalid osv-scanner report"
    return vulnerability_count == 0, f"vulnerabilities={vulnerability_count}"


def _count_named_lists(value: Any, names: set[str]) -> int | None:
    found = False
    invalid = False
    count = 0

    def walk(node: Any) -> None:
        nonlocal count, found, invalid
        if isinstance(node, dict):
            for key, child in node.items():
                if key.lower() in names:
                    if not isinstance(child, list):
                        invalid = True
                        return
                    found = True
                    count += len(child)
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(value)
    return count if found and not invalid else None


def _sbom_check(path: Path) -> tuple[bool, str]:
    payload = _read_json_report(path)
    if not isinstance(payload, dict):
        return False, "invalid SBOM report"
    components = payload.get("components")
    packages = payload.get("packages")
    if payload.get("bomFormat") == "CycloneDX" and isinstance(components, list):
        return bool(components), f"components={len(components)}"
    if isinstance(payload.get("spdxVersion"), str) and isinstance(packages, list):
        return bool(packages), f"packages={len(packages)}"
    return False, "unsupported SBOM format"


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from exc
