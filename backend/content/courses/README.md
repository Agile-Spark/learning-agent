# 课程导入包（T3.1 壳 + T3.2 内容）

> **T3.2 内容验收（代理签字）**：三门 YAML 已去掉 stub，`content_status=t32_accepted`。  
> 详见 [北辰-T3.2-课纲验收签字](../../../docs/releases/MVP-5.0/specs/北辰-T3.2-课纲验收签字.md)。  
> **仍非「公开灰度」唯一门槛**：还需 MVP 发布门槛其余条目（安全、可观测、法务年龄、沙箱/DPA 等）。  
> **不宣称**：掌握权重已校准；内容仅达 T3.2 人工课纲验收。

## 格式

- 文件：YAML（推荐，`.yaml` / `.yml`）或 JSON（`.json`）
- `schema_version`: `1`
- `course_version_id` / `node_id` 须与 T2.3 冻结目录 `catalog_v0_mock` 对齐（本包已对齐；**5 节点/门冻结**）

## `content_status` 含义

| 值 | 含义 |
| --- | --- |
| `skeleton` | T3.1 骨架 stub |
| `draft` / `reviewed` | 编辑中 / 内部评审 |
| `t32_accepted` | **T3.2 北辰内容验收通过**（代理签字有效；教研到岗后复核） |

版本生命周期 `status=published` 仍表示「可被 Goal 锁定」；与编辑完整度 `content_status` 正交。

## 校验（导入成功才 published）

1. DAG 无环；`prereqs` 引用必须存在于本包节点
2. 每个节点必须内嵌 `script`（非空 `levels`）与 `rubric`（非空 `criteria`）
3. 节点目标含 `objectives.prerequisites` / `question_chain` / `practice` / `transfer`

## 导入

在 `backend/`：

```bash
uv run python -m app.cli import-course --file content/courses/c1_llm_v0.yaml
uv run python -m app.cli import-course --file content/courses/c2_rag_v0.yaml
uv run python -m app.cli import-course --file content/courses/c3_agent_v0.yaml
```

`CurriculumStore` 为**进程内**存储（与 GoalStore 相同，**非多实例**；CLI 导入只影响当前进程）。API 进程需在同进程导入，或后续接 DB。

## 样例

| 文件 | course_version_id | 主题 | content_status |
| --- | --- | --- | --- |
| `c1_llm_v0.yaml` | `cv_mock_c1_llm_v0` | C1 LLM | `t32_accepted` |
| `c2_rag_v0.yaml` | `cv_mock_c2_rag_v0` | C2 RAG | `t32_accepted` |
| `c3_agent_v0.yaml` | `cv_mock_c3_agent_v0` | C3 Agent·LangGraph | `t32_accepted` |

## 节点 → 完成项目产物（摘要）

完整映射表见签字文档。摘要：

- **C1** → 技术问答助手：API 调用、提示、schema、失败解释、`eval_assistant` 评测脚本
- **C2** → 个人知识库问答：切片、检索、引用、错误分析、换料/top-k 抽检表
- **C3** → 迷你 Agent：状态图、工具闭环、checkpoint、HITL、`eval_agent` 基础评测
