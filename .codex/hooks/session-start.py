import json
import sys

import hook_state


def main():
    context = "按 AGENTS.md 读取 .codex/TEAM.md、常驻规则与当前 IMPACT Stage Packet；只传增量和 HANDOFF 短卡。"
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError("无效 Hook 输入")
        hook_state.start(hook_state.ROOT, payload)
    except (OSError, ValueError, RuntimeError, hook_state.subprocess.SubprocessError):
        context += "会话基线未建立；Stop 将保守检查相关脏文件。"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
