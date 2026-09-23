# IMPACT · <MVP-x.y> 影响面简报

> **硬上限：≤80 行且 ≤6000 字符（含空白与换行）。** 北辰提供范围，STATUS 指定 writer 唯一写入；其他角色只交差分。历史只经精确指针进入，禁止默认通读 `docs/releases/**` 与无关过程件。

| 字段 | 值 |
| --- | --- |
| 版本 | MVP-x.y |
| 范围负责人 / 唯一写入者 | 北辰 / 与 STATUS writer 一致 |
| 流程档位 | 普通 / 完整；轻量无需本表；不适用产物 N/A + 理由 |
| 日期 | YYYY-MM-DD |
| 目标一句话 | |

## 1. 本轮范围（In / Out）

| 类型 | 条目 |
| --- | --- |
| In | |
| Out（本轮明确不做） | |

## 2. 实施权威（获批 initiative 增量优先，未涉及部分用 baseline）

| 路径 | 章节/行段（必填） | revision（必填） | 为何触及 |
| --- | --- | --- | --- |
| `docs/baseline/...` | | | |
| `docs/initiatives/...` | | 获批 revision / STATUS 授权 ID | 明确批准范围；验收并生效后才回写 |

## 3. 继承项（须关注的历史，仅指针）

| ID / 来源路径 | 章节/行段 + revision（必填） | 一句话 | 本轮动作 |
| --- | --- | --- | --- |
| OPEN-ITEMS / 上版 DELIVERY 未实现 / 既有决议 | | | 纳入 / 顺延 / 关闭 |

> 只填需要本轮处理或避让的项；不要粘贴旧文档正文。

## 4. 建议参与角色（按影响面裁剪）

| 角色 | 是否调度 | 理由 |
| --- | --- | --- |
| 北辰 | 是 | 范围与收口 |
| 流光 | | |
| 丹青 | | 无视觉大改则否 |
| 穹顶 | | |
| 灵枢 | | |
| 镇岳 | | |
| 云舟 | | |
| 玄武 / 织梦 / 明镜 | | 按阶段再开 |

**禁止**默认七方全开；未点名角色不主动写完整规格。

## 5. 当前读取入口（正式交接/长文用 packet，高频代码用路径和片段）

| 当前子阶段 / task | manifest 路径 / 批准 revision | 阅读目的 |
| --- | --- | --- |
| 与 STATUS 一致 | 按需 `packets/<task>.json` / 批准 revision，或代码路径 + 片段；并行逐项列出 | |

指定 writer 维护 manifest：包层 `stage/task/revision/instructions/files`；文件项 `path/start/end`（1-based 闭区间）。`source=approved`（默认）用整文件字节 `sha256`；`source=working` 用选中行 UTF-8 内容 `fragment_sha256`，两种指纹互斥；算法见 context-budget。revision 是任务批准修订，指纹实算。
并行任务使用独立清单；不接受类别或通配目录授权。章节定位须落到行段；执行 `.codex/scripts/check_context.py --packet <路径>` 验证，`--emit` 仅输出验证后片段。
正常代码/片段/指纹更新只刷新必要指针，不重建代理或重新审批；实际批准范围、阶段、任务边界变化或预算耗尽才交接重建。超范围读取回报调度与 writer。
