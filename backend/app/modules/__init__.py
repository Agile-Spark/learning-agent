"""产品业务模块包（方案 B · 渐进落地）。

依赖方向（只增不减）：
  entrypoints / api → modules.*.public
  modules → domain + ports；adapters 实现 ports
  **禁止** modules 导入 agents / runtime 具体执行器

本包与遗留 ``app.application`` / ``app.domain`` 并存；新 Classroom v2 逻辑优先落此处。
"""
