import json
import sys

import hook_state


def main():
    context = "按 AGENTS.md 与 .codex/TEAM.md 选档；轻量任务只读相关路径，正式交接按需使用 IMPACT/packet。已在上下文的规则不重读。"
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
