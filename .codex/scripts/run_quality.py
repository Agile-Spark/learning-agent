import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".codex/hooks"))
from hook_state import SCOPES, run_quality


def main():
    parser = argparse.ArgumentParser(description="执行范围质量门禁并保存可复用收据")
    parser.add_argument("scope", choices=SCOPES)
    parser.add_argument("--force", action="store_true", help="强制执行，发布验证必须使用")
    arguments = parser.parse_args()
    try:
        code, summary = run_quality(ROOT, arguments.scope, arguments.force)
    except (OSError, ValueError, RuntimeError):
        print("验证收据处理失败；不得宣称通过", file=sys.stderr)
        return 1
    print(summary)
    return code


if __name__ == "__main__":
    sys.exit(main())
