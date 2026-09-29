# IMPACT · MVP-5.8

| 字段 | 值 |
| --- | --- |
| 版本 | MVP-5.8 |
| 范围负责人 / 唯一写入者 | 北辰 `/root/beichen_requirements`（主调度委派） |
| 流程档位 | 完整：全站旧运行实现退役，涉及跨模块、权限与数据处置 |
| 日期 | 2026-09-28 |
| 目标一句话 | 以 v2 能力完整承接现行功能，退役全站 v1 专属运行实现，保留仍被 v2 复用的通用逻辑并清理冗余。 |

## 1. 本轮范围

| 类型 | 条目 |
| --- | --- |
| In | 本地全量清理确认的 v1 专属可执行逻辑及其调用、注册、配置、队列、旧测试夹具和专属依赖；构建产物不得包含旧可执行链路。补齐经用户逐项决定保留的 v2 承接缺口；仅保留有明确 v2 引用的通用逻辑，并建立豁免清单与证据。v1 专属逻辑不得留下后续处理项。 |
| In 的已知线索 | API v1 路由已退役、新课堂 Agent Worker 已接入；`ClassroomService`、`adapters/langgraph` 仍有残留，须依引用清单判定去留，不能据名称直接删除。 |
| Out | 新教学能力、无关视觉或信息架构改造、扩大代码执行审批动作、生产发布或公开灰度。本轮不再计划旧历史数据删除或自动重建；不得将 v1 专属代码延期到后续版本。 |
| 边界 | 有效 v1 DTO/事件 schema 编号、v1 退役负向测试、历史 release/审计和必要迁移须保留；文档历史字符串不等于遗留逻辑。goal profile/delete 等 v2 新增能力不可记作旧功能。保护重建后新数据。 |

## 2. 当前权威与证据指针

| 路径 | 相关段落 / revision | 用途 |
| --- | --- | --- |
| `docs/initiatives/MVP-5.8/product/v2全面替代v1需求草案.md` | 全文 / review-2026-09-28-0.5，用户已批准；SHA-256 `3372a973db4cb8e57cfee753684ee9b1ed851636ca5327499c4c7814dfbad3b0` | 技术设计权威，仅限批准范围；开发准入、实施验收与发布仍待门禁 |
| `docs/releases/RELEASE-1.0/STATUS.md` | “T5 全站切换”“T1 全站 v1 cutover”“需求验收” / accepted | 已完成 API 切换及本地验收；不推定旧内部实现已清净 |
| `docs/releases/RELEASE-1.0/DELIVERY.md` | “已交付范围”“未交付与本次不执行” / 2026-09-26 | 上版交付与保留边界；归档快照不改写 |
| `docs/baseline/architecture/OPEN-ITEMS.md` | “若未来对外灰度” / 现行 | 发布与生产约束继续有效；不因本轮清理自动关闭 |
| `docs/临时.md` | 第 1 行 / 未批准线索 | 提及旧 ClassroomService、LangGraph 适配器和历史数据；仅作为收集线索 |
| `backend/app/application/classroom_service.py`、`backend/app/adapters/langgraph/`、`backend/app/entrypoints/agent_worker/` | 文件清单 / 工作代码 | 实现阶段依引用与运行证据盘点；收集期不推定删除结论 |
| `docs/initiatives/MVP-5.8/specs/技术设计.md`、`specs/去留判定账本.md`、`specs/四层证据计划.md`、`specs/任务卡.md` | `design-2026-09-28-0.4` / 设计已完成 | 架构、判定、证据与任务权威；Q-03 已决为不迁移旧语义，进入 T2；Q-02 关闭。T6 改走用户授权 dev 宿主路径 |

## 3. 继承与避让

| 来源 | 本轮动作 |
| --- | --- |
| `docs/releases/RELEASE-1.0/DELIVERY.md` “未交付与本次不执行” | 继承未发布、历史迁移不在上版范围的边界；Q-02 因用户报告手动清理而关闭，不再计划旧数据删除。 |
| `docs/baseline/architecture/OPEN-ITEMS.md` “若未来对外灰度” | 顺延；本轮不宣称生产就绪。 |
| `docs/initiatives/MVP-5.6/STATUS.md` 当前实现阶段 | 避让学习目标删除在途改动；相关共享逻辑以实际依赖盘点，不能撤销其实现。 |

## 4. 需求评审参与角色

| 角色 | 裁剪结论 |
| --- | --- |
| 北辰 | 收集、范围、UAT 与产品验收。 |
| 穹顶、灵枢 | 跨模块依赖、Agent Worker 与旧链路去留评审。 |
| 镇岳、明镜 | 权限不倒退、旧入口负向与 v2 回归评审。 |
| 云舟 | 已参加需求评审；复核重建后启动、所需 schema 初始化和运行产物边界。 |
| 流光、丹青、织梦 | 当前无新交互/视觉；流光、丹青 N/A。织梦仅当盘点发现前端 v1 运行引用时参与。 |
| 玄武 | 评审通过且技术设计准入后处理后端实现。 |

## 5. 当前读取入口

T6-dev 以 `packets/implementation-t6.json` 为入口：Docker 镜像/Compose 启动 N/A（用户授权 dev 路径）。本地 DB/Redis、Alembic `0014`、`langgraph_runtime_dev`、API/前端 dev 路径已有部分收据；Worker、uv/frontend 构建与 T5b 仍待验证，不宣称清零。Q-02 已关闭，本轮不清旧数据。
