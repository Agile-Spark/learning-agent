import argparse
import hashlib
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
STAGES = {"收集", "评审", "技术设计", "实现", "测试", "发布"}


def load_limits(root):
    return json.loads((root / ".codex/context-limits.json").read_text(encoding="utf-8"))


def check_card(path, kind, limits):
    content = path.read_text(encoding="utf-8")
    lines = content.splitlines()
    if len(content) > limits[f"{kind}_chars"] or len(lines) > limits[f"{kind}_lines"]:
        raise ValueError(f"{path.name} 超过 {kind} 字符/行数预算")
    if any(len(line) > limits["card_line_chars"] for line in lines):
        raise ValueError(f"{path.name} 存在超长单行")


def check_static(root, limits):
    entries = ["AGENTS.md", ".codex/TEAM.md", ".codex/rules/context-budget.md"]
    total = sum(len((root / entry).read_text(encoding="utf-8")) for entry in entries)
    if total > limits["bootstrap_chars"]:
        raise ValueError(f"常驻包 {total} 字符，超过 {limits['bootstrap_chars']}")
    template = root / "docs/initiatives/_template"
    check_card(template / "HANDOFF.md", "handoff", limits)
    check_card(template / "IMPACT.md", "impact", limits)
    return total


def validate_packet(root, packet, limits):
    if not isinstance(packet, dict):
        raise ValueError("packet 必须是对象")
    for field in ["task", "revision", "instructions"]:
        if not isinstance(packet.get(field), str) or not packet[field].strip():
            raise ValueError(f"packet 缺少非空字段 {field}")
    if not isinstance(packet.get("stage"), str) or packet["stage"] not in STAGES:
        raise ValueError("packet 阶段无效")
    fragments = packet.get("files")
    if not isinstance(fragments, list) or not 1 <= len(fragments) <= limits["packet_fragments"]:
        raise ValueError("packet 片段数量超限或为空")
    total = len(json.dumps(packet, ensure_ascii=False))
    if total > limits["packet_chars"]:
        raise ValueError("packet 清单/指令已超过预算")
    seen = {}
    rendered = [f"阶段：{packet['stage']}；任务：{packet['task']}；修订：{packet['revision']}\n{packet['instructions']}\n"]
    for fragment in fragments:
        if not isinstance(fragment, dict):
            raise ValueError("片段必须是对象")
        relative = fragment.get("path")
        if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
            raise ValueError("片段 path 必须为仓库相对路径")
        path = (root / relative).resolve()
        try:
            path.relative_to(root.resolve())
        except ValueError:
            raise ValueError("片段路径越出仓库") from None
        start, end = fragment.get("start"), fragment.get("end")
        if type(start) is not int or type(end) is not int or start < 1 or end < start:
            raise ValueError("片段必须提供有效的 start/end 闭区间")
        for previous_start, previous_end in seen.setdefault(path, []):
            if start <= previous_end and end >= previous_start:
                raise ValueError("同包包含重复或重叠片段")
        seen[path].append((start, end))
        source_kind = fragment.get("source", "approved")
        if source_kind not in ("approved", "working"):
            raise ValueError("片段 source 必须为 approved 或 working")
        hash_field = "sha256" if source_kind == "approved" else "fragment_sha256"
        other_field = "fragment_sha256" if source_kind == "approved" else "sha256"
        if other_field in fragment:
            raise ValueError("批准资料与工作片段指纹不能混用")
        expected = fragment.get(hash_field)
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError(f"片段缺少有效 {hash_field} 修订指纹")
        if source_kind == "approved":
            digest = hashlib.sha256()
            with path.open("rb") as source:
                for chunk in iter(lambda: source.read(65536), b""):
                    digest.update(chunk)
            if digest.hexdigest() != expected:
                raise ValueError("批准资料源文件修订已变化，请核对受影响批准范围")
        selected = []
        count = 0
        last_line = 0
        with path.open(encoding="utf-8", newline="") as source:
            for number, line in enumerate(source, 1):
                last_line = number
                if start <= number <= end:
                    count += len(line)
                    if count > limits["fragment_chars"]:
                        raise ValueError("单片段超过字符预算，请缩小行段")
                    selected.append(line)
                if number >= end:
                    break
        if last_line < end:
            raise ValueError("片段行号超出文件范围")
        selected_text = "".join(selected)
        if source_kind == "working" and hashlib.sha256(selected_text.encode("utf-8")).hexdigest() != expected:
            raise ValueError("工作片段已变化，请更新行段和片段指纹；不自动撤销需求批准")
        heading = f"\n--- {relative}:{start}-{end} ---\n"
        total += count + len(heading)
        if total > limits["packet_chars"]:
            raise ValueError("Stage Packet 总字符数超限，请拆分任务")
        rendered.append(heading + selected_text)
    output = "".join(rendered)
    if len(output) > limits["packet_chars"]:
        raise ValueError("输出超过 Stage Packet 字符预算")
    return output, total


def main():
    parser = argparse.ArgumentParser(description="验证上下文包及短卡预算，不统计客户端真实 token。")
    parser.add_argument("--static", action="store_true")
    parser.add_argument("--packet", type=Path)
    parser.add_argument("--handoff", type=Path)
    parser.add_argument("--impact", type=Path)
    parser.add_argument("--emit", action="store_true")
    args = parser.parse_args()
    if not any([args.static, args.packet, args.handoff, args.impact]) or (args.emit and not args.packet):
        parser.error("指定检查目标；--emit 必须与 --packet 一起使用")
    error_limit = 2400
    try:
        limits = load_limits(ROOT)
        error_limit = limits["tool_output_chars"]
        if args.static:
            total = check_static(ROOT, limits)
            print(f"常驻包 {total}/{limits['bootstrap_chars']} 字符；模板预算通过", file=sys.stderr)
        for kind in ["handoff", "impact"]:
            path = getattr(args, kind)
            if path:
                check_card(path, kind, limits)
                print(f"{kind} 预算通过", file=sys.stderr)
        if args.packet:
            packet = json.loads(args.packet.read_text(encoding="utf-8"))
            output, total = validate_packet(ROOT, packet, limits)
            print(f"Stage Packet {total}/{limits['packet_chars']} 字符，通过", file=sys.stderr)
            if args.emit:
                print(output, end="")
    except (OSError, UnicodeError, ValueError) as error:
        print(f"上下文检查失败：{error}"[:error_limit - 1], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
