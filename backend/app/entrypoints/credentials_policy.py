"""L1 密钥矩阵只读钩子（与 ``secret_matrix`` 对齐；供业务代码查询）。

强制门禁仍由 ``assert_process_secret_matrix`` 在进程启动时执行。
"""

from __future__ import annotations


def model_credentials_permitted(service_name: str) -> bool:
    """True when this ``SERVICE_NAME`` may hold live model vendor credentials."""
    return service_name.strip().lower() == "agent_worker"
