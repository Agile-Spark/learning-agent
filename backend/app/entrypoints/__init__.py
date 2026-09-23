"""进程入口包（方案 B · entrypoints；与云舟 Compose 三进程对齐）。

| 子包 | SERVICE_NAME | 职责 |
| --- | --- | --- |
| ``api`` | ``api`` | HTTP；L1 禁止模型／沙箱供应商密钥 |
| ``agent_worker`` | ``agent_worker`` | Run 领取／runtime／Agent；可持模型钥 |
| ``sandbox_worker`` | ``sandbox_worker`` | 沙箱 Job；可持 E2B 钥 |

密钥门禁见 ``secret_matrix.assert_process_secret_matrix``。
"""

from app.entrypoints.credentials_policy import model_credentials_permitted
from app.entrypoints.secret_matrix import SecretMatrixViolation, assert_process_secret_matrix

__all__ = [
    "SecretMatrixViolation",
    "assert_process_secret_matrix",
    "model_credentials_permitted",
]
