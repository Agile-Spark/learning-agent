import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCOPES = ("backend", "frontend", "team")
RECEIPT_TTL = 1800


def scope_for(path):
    if path == "AGENTS.md" or path.endswith("/AGENTS.md"):
        return "team"
    if path.startswith((".codex/", "docs/initiatives/_template/")):
        return "team"
    if path.endswith(".md"):
        return None
    if path.startswith("backend/") or path in ("pyproject.toml", "uv.lock"):
        return "backend"
    if path.startswith("frontend/"):
        return "frontend"
    if "/" not in path and (path.startswith(("docker-compose", "compose.", "Dockerfile", ".env")) or path in ("Makefile", ".dockerignore")):
        return "shared"
    return None


def affected_scopes(paths):
    scopes = {scope_for(path) for path in paths} - {None}
    if "shared" in scopes:
        scopes.remove("shared")
        scopes.update(("backend", "frontend"))
    return scopes


def git(root, *args):
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=30)
    if result.returncode:
        raise RuntimeError("git 检测失败")
    return result.stdout


def names(output):
    return {os.fsdecode(name) for name in output.split(b"\0") if name}


def snapshot(root):
    paths = names(git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"))
    result = {}
    for name in sorted(paths):
        if not scope_for(name):
            continue
        path = root / name
        if path.is_symlink():
            content = os.fsencode(os.readlink(path))
        elif path.is_file():
            content = path.read_bytes()
        elif path.exists():
            raise RuntimeError("不支持的工作区文件类型")
        else:
            continue
        result[name] = hashlib.sha256(content).hexdigest()
    return result


def dirty_scopes(root):
    paths = names(git(root, "diff", "--name-only", "--no-renames", "-z"))
    paths |= names(git(root, "diff", "--cached", "--name-only", "--no-renames", "-z"))
    paths |= names(git(root, "ls-files", "--others", "--exclude-standard", "-z"))
    return affected_scopes(paths)


def state_path(root, payload):
    session = payload.get("session_id")
    if not isinstance(session, str) or not session:
        raise ValueError("缺少 session_id")
    key = hashlib.sha256(session.encode("utf-8")).hexdigest()
    return root / ".local/codex" / (key + ".json")


def read_state(path):
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        if state.get("version") != 1 or not isinstance(state.get("snapshot"), dict):
            return None
        if not all(isinstance(key, str) and isinstance(value, str) for key, value in state["snapshot"].items()):
            return None
        if not isinstance(state.get("failures"), dict) or any(key not in SCOPES or not isinstance(value, str) for key, value in state["failures"].items()):
            return None
        return state
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def write_state(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".state-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(state, stream, ensure_ascii=True)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def start(root, payload):
    path = state_path(root, payload)
    if path.exists() or payload.get("source") in ("resume", "compact"):
        return
    write_state(path, {"version": 1, "snapshot": snapshot(root), "failures": {}})


def run_scope(root, scope, directory):
    descriptor, filename = tempfile.mkstemp(dir=directory, prefix=scope + "-", suffix=".log")
    command = ["bash", ".codex/hooks/quality-gate.sh", scope]
    environment = dict(os.environ, CODEX_PYTHON=sys.executable)
    with os.fdopen(descriptor, "wb") as stream:
        try:
            result = subprocess.run(command, cwd=root, env=environment, stdout=stream, stderr=stream, timeout=270)
            code = result.returncode
        except subprocess.TimeoutExpired:
            code = 124
        except OSError:
            code = 127
        stream.write(("{}\nexit_code={}\n".format(" ".join(command), code)).encode("utf-8"))
    return code, "{}；退出码={}；日志={}".format(" ".join(command), code, Path(filename).relative_to(root).as_posix())


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def validation_input(root, scope):
    paths = names(git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"))
    implementation = {".codex/hooks/hook_state.py", ".codex/hooks/quality-gate.sh", ".codex/scripts/run_quality.py", ".codex/hooks/{}-quality.sh".format(scope)}
    selected = {name for name in paths if scope_for(name) in (scope, "shared") or name in implementation}
    if scope == "backend":
        selected.update(name for name in paths if name.endswith(".py") and not name.startswith(("frontend/", ".codex/")))
    selected.update(implementation)
    for directory in (root, root / scope):
        selected.update(path.relative_to(root).as_posix() for path in directory.glob(".env*"))
    files = {}
    for name in sorted(selected):
        path = root / name
        if path.is_file():
            files[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        elif path.exists():
            raise RuntimeError("无法确认验证输入")
        else:
            files[name] = None
    environment = dict(os.environ, CODEX_PYTHON=sys.executable)
    tools = {}
    for command in ("bash", "git") + {"backend": ("uv",), "frontend": ("node", "yarn"), "team": ()}[scope]:
        executable = shutil.which(command)
        if executable is None:
            tools[command] = None
            continue
        result = subprocess.run([executable, "--version"], cwd=root / scope if (root / scope).is_dir() else root, env=environment, capture_output=True, timeout=10)
        if result.returncode:
            raise RuntimeError("无法确认工具版本")
        tools[command] = digest([executable, result.stdout.hex(), result.stderr.hex(), Path(executable).stat().st_mtime_ns])
    dependencies = {}
    for relative in {"backend": (".venv", "backend/.venv"), "frontend": ("frontend/node_modules", "frontend/.yarn", "frontend/.pnp.cjs", "frontend/.pnp.loader.mjs"), "team": ()}[scope]:
        base = root / relative
        entries = [base]
        if base.is_dir():
            entries.extend(base.rglob("*"))
        for path in entries:
            if relative == "frontend/node_modules" and path != base:
                if path.relative_to(base).parts[0] in (".vite", ".vite-temp"):
                    continue
            if path.exists():
                name = path.relative_to(root).as_posix()
                if path.is_dir() and not path.is_symlink():
                    dependencies[name] = ["directory"]
                else:
                    stat = path.stat()
                    dependencies[name] = [stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, os.readlink(path) if path.is_symlink() else None]
    return {"source": digest(files), "environment": digest([environment, platform.platform(), sys.version, sys.executable, tools, dependencies]), "command": ["bash", ".codex/hooks/quality-gate.sh", scope]}


def safe_validation_input(root, scope):
    try:
        return validation_input(root, scope)
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return None


def matching_receipt(root, scope, inputs=None):
    if inputs is None:
        inputs = safe_validation_input(root, scope)
    if inputs is None:
        return None
    try:
        receipt = json.loads((root / ".local/codex" / ("receipt-" + scope + ".json")).read_text(encoding="utf-8"))
        if not isinstance(receipt, dict) or not isinstance(receipt.get("summary"), str) or len(receipt["summary"]) > 600:
            return None
        finished = receipt.get("finished")
        if type(finished) not in (int, float) or not math.isfinite(finished):
            return None
        age = time.time() - receipt["finished"]
        if receipt["version"] == 1 and receipt["scope"] == scope and receipt["exit_code"] == 0 and receipt["before"] == inputs == receipt["after"] and 0 <= age <= RECEIPT_TTL:
            return receipt
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        pass
    return None


def run_quality(root, scope, force=False):
    if scope not in SCOPES:
        raise ValueError("未知验证范围")
    directory = root / ".local/codex"
    directory.mkdir(parents=True, exist_ok=True)
    before = safe_validation_input(root, scope)
    receipt = None if force or before is None else matching_receipt(root, scope, before)
    if receipt:
        return 0, "复用成功验证收据；" + receipt["summary"]
    started = time.time()
    code, summary = run_scope(root, scope, directory)
    after = safe_validation_input(root, scope)
    if code == 0 and (before is None or after != before):
        summary += "；输入未能证明稳定，不缓存本次成功"
    write_state(directory / ("receipt-" + scope + ".json"), {"version": 1, "scope": scope, "before": before, "after": after, "started": started, "finished": time.time(), "exit_code": code, "summary": summary})
    return code, summary


def stop(root, payload):
    path = state_path(root, payload)
    state = read_state(path)
    current = snapshot(root)
    warning = ""
    if state is None:
        affected = dirty_scopes(root)
        state = {"version": 1, "snapshot": {}, "failures": {}}
        warning = "会话基线缺失或损坏，已保守检查相关脏文件；无法证明此前变更已验证。"
    else:
        previous = state["snapshot"]
        affected = affected_scopes(name for name in set(previous) | set(current) if previous.get(name) != current.get(name))
    summaries = []
    new_failure = False
    path.parent.mkdir(parents=True, exist_ok=True)
    for scope in SCOPES:
        if scope not in affected:
            if scope in state["failures"]:
                receipt = matching_receipt(root, scope)
                if receipt:
                    state["failures"].pop(scope)
                    summaries.append("后续成功收据已清除旧失败；" + receipt["summary"])
            continue
        code, summary = run_quality(root, scope)
        summaries.append(summary)
        if code:
            state["failures"][scope] = summary
            new_failure = True
        else:
            state["failures"].pop(scope, None)
    state["snapshot"] = current
    state.pop("detection_error", None)
    write_state(path, state)
    if state["failures"]:
        summary = "质量门禁未通过。" + "\n".join(state["failures"].values())
        if new_failure and not payload.get("stop_hook_active", False):
            return {"decision": "block", "reason": warning + summary + "\n请修复本轮问题；既有无关失败仅报告。"}
        return {"systemMessage": warning + summary + "\n未变化的失败不重复执行；不得宣称通过。"}
    if warning or summaries:
        return {"systemMessage": warning + "\n".join(summaries)}
    return {}


def detection_failure(root, payload):
    message = "会话质量检测未完成（状态、Git 或文件读取异常）；未宣称通过，请修复检测环境。"
    repeated = bool(payload.get("stop_hook_active", False))
    try:
        path = state_path(root, payload)
        state = read_state(path)
        if state is not None:
            repeated = repeated or state.get("detection_error", False)
            state["detection_error"] = True
            write_state(path, state)
    except (OSError, ValueError):
        pass
    return {"systemMessage": message} if repeated else {"decision": "block", "reason": message}
