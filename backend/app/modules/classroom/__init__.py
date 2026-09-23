"""Classroom 业务模块：消息、教学状态、Run 受理与 journal。

不感知 LangGraph 节点、checkpoint 或模型供应商（方案 B §4.1）。
"""

from app.modules.classroom.public import ClassroomV2Facade, get_classroom_v2_facade

__all__ = ["ClassroomV2Facade", "get_classroom_v2_facade"]
