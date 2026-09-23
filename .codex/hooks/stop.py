import json
import sys

import hook_state


def main():
    payload = {}
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            payload = {}
            raise ValueError("无效 Hook 输入")
        response = hook_state.stop(hook_state.ROOT, payload)
    except (OSError, ValueError, RuntimeError, hook_state.subprocess.SubprocessError):
        response = hook_state.detection_failure(hook_state.ROOT, payload)
    print(json.dumps(response, ensure_ascii=False))


if __name__ == "__main__":
    main()
