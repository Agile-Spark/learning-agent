# 明镜 · MVP-5.4 质量结论

| 项目 | 内容 |
| --- | --- |
| 日期 | 2026-09-19；同日复核 D-54-1，独立复跑第 23 条，并核对第 24 条 |
| 角色 | 明镜 |
| 对照 | 产品决议、需求草案验收第 1–10 条与复-1/2/3、穹顶 T11、镇岳 H1–H5（只对照结果） |
| 结论 | **不允许宣称 MVP-5.4 收口** |

本文不改产品决议、不改 `STATUS.md`、不关开放项、不写密钥或环境文件内容。

---

## 测试范围

只核对本版已经实现、且用户能复测的结果：

- 诊断开场、计数、追问上限、结束条件、不写掌握
- 课纲生成中 / 失败 / 放弃 / 确认页三种方式 / 不完整不能确认
- 未确认不能上课，确认后课堂用已保存节点稿
- 画像重新生成
- 练习失败关闭、文案、重试、快照与属主
- 有库时重启后仍能读到的新对象，以及删除是否覆盖这些对象
- 沙箱除超时以外的资源底线（镇岳 H1 第 8 点）

明确非目标不记失败：对外灰度、staging E2B 对抗实跑、生产登录、语音、积分、已会跳过、公共三门课、模型判通过、当天配额与登录防刷落库、备份已清空。

## 执行环境

- 本机 macOS，后端 Python 3.12，`uv run`；前端 Yarn。未用 npm / pip。
- 指定套件在 `APP_ENV=test`、假模型下跑完。24 条跳过是旧的冻结四题 / 目录确认用例，原因写明「MVP-5.4 已去掉该路径」，不是本版失败。
- 独立探针在导入应用前固定 `APP_ENV=test`，并去掉数据库与 Redis 地址，日志为 `db_engine_skipped`。落库探针只用临时 sqlite 文件，清空内存后再读回。
- 第 24 条有一次本机已登录浏览器点击（Chrome headless，`localhost:3000`，2026-09-19T11:48:13Z 至 11:49:34Z，进程退出码 0）。第 23 条另有一次供应商隔离环境实跑（见该条与命令记录），不是 staging 对抗实跑，也没有把桩传输当成那次证据。练习重试不是对外发布证明。

## 统计

| 结果 | 条数 | 说明 |
| --- | --- | --- |
| 通过 | 24 | 见对照表。第 18、20 条经复核由失败改为通过。第 23 条经独立实跑由未覆盖改为通过。第 24 条经点击记录与代码核对由未覆盖改为通过 |
| 失败 | 0 | D-54-1 已关闭。没有其他本版失败 |
| 未覆盖 | 0 | 编号对照没有剩余未覆盖项。对外灰度与 staging 对抗实跑仍不计入，不因此收口 |
| 不计入 | — | 明确非目标，开放项保持打开 |

指定自动化：`52 passed, 24 skipped`。前端相关单测：`2` 个文件、`30 passed`。

## 逐条对照

| # | 口径 | 结果 | 证据 |
| --- | --- | --- | --- |
| 1 | 创建即开场，不再走冻结四题；只数非空作答 | 通过 | `test_create_opens_diagnostic_not_bank`：`bank_ref` 为空，`answered_count=1`。空白回答 400 且 `counted=false`，计数仍为 1 |
| 2 | 开场算 1 次；追问上限来自环境变量，开场不计入那 5 次 | 通过 | 默认值为 5。把追问上限设为 1 后，会话里 `counted_answers=1`、`followup_limit=1`，总上限是 1+1 |
| 3 | 空白和模型失败不计数 | 通过 | 空白见上。追问上限为 2 时，下一题调用失败返回 502，计数仍为 1，状态仍是诊断中 |
| 4 | 满额或用户结束才生成；模型不能自己宣布问完 | 通过 | 用户结束先进入 `generating`（不可确认、无草稿），排空任务后才可确认。模型输出带结束标记时 502，诊断不结束 |
| 5 | 诊断不写掌握、不跳过节点 | 通过 | 结束后掌握列表为空。课纲契约拒绝掌握 / 跳过字段。个人课课堂若决策含跳过或另起路径，返回 502，并不采用该转移 |
| 6 | 生成中、失败不能进可确认页 | 通过 | 生成中 `can_confirm=false` 且没有草稿。前端单测同样拒绝这两态 |
| 7 | 放弃后用同一份诊断重生成；失败不得恢复已放弃旧稿 | 通过 | 放弃返回 202。这次生成失败后相位是 `generation_failed`，草稿为空，响应里没有旧标题 |
| 8 | 确认页一份草稿；方式 A 直接确认，方式 B 手改（含增节点） | 通过 | 不改内容确认后状态为 `active`。手改增加一节且稿够长时，保存为 2 个节点并可确认。接口只返回一份 `plan` |
| 9 | 方式 C 默认最多 5 轮；到顶后不能再向模型优化，仍可手改 | 通过 | 默认 5。上限设为 1 时，第二轮 422 `REFINE_LIMIT_REACHED`，随后手改仍 200 |
| 10 | 缺完成项目等则 `PLAN_INCOMPLETE`，确认失败草稿还在（复-1） | 通过 | 完成项目置空后确认 422，相位仍是待确认，空完成项目还在。前端单测覆盖缺路径、空课堂稿、空完成项目 |
| 11 | 未确认不能上课；入口说明先确认保存 | 通过 | 未确认创建课堂 422 `GOAL_NOT_CONFIRMED`。目标页与课堂页文案为「先确认保存」及对应英文。未确认门禁这次浏览器没有单独点过。已确认后的进入课堂见第 24 条 |
| 12 | 确认后课堂只讲已保存的当前节点稿 | 通过 | 确认后创建课堂 201。开场文本取已锁定草稿的当前（第一个）节点稿，不是目录回退。后加的节点不是开场，这符合「当前节点」 |
| 13 | 画像只改摘要；失败不写；无角色 422；缺 locale 400；无英文占位句 | 通过 | 无角色 422 `ROLE_REQUIRED`。有角色但没有 locale 时 400。中文摘要不含 `T1.2 mock regenerate`，角色不变。失败 502 后版本与摘要不变 |
| 14 | 练习默认不是 mock 记通过；超时或隔离不可用不得 `passed=true` | 通过 | 默认后端是 `e2b`。未配置时运行 503 `SANDBOX_UNAVAILABLE`，文案不含 mock。弱隔离后端名同样 503。超时夹具不写掌握、`passed` 不为 true |
| 15 | 中英文案、可重试且无次数上限；检查未过不用这组文案 | 通过 | 中文「系统异常，请联系客服」，英文 `System error. Please contact customer service.`。重试是再提交一次，代码里没有次数闸。检查未过走未通过，不走这组文案 |
| 16 | stdout/stderr 只展示；同一练习多份快照；属主可列、他人 404 | 通过 | `test_stdout_not_treated_as_instructions`、`test_put_code_creates_immutable_snapshot`、`test_me_practices_list_cursor_and_isolation`、`test_cross_user_practice_404` |
| 17 | 有库时重启后属主仍能读到掌握、练习（含快照字节与 run）、项目、徽章、证据、导出/删除申请及导出文件、后台任务 | 通过 | 临时 sqlite：写入后清空内存再绑定，上述对象都能按属主读回，快照正文与导出字节一致。这不是「没有库的单测」。没有使用本机环境文件里的密钥。不是 Postgres 进程重启，产品不验收数据库种类 |
| 18 | 除超时外的内存或等价限制 | **通过** | 供应商创建 JSON 仍没有 memory 字段。记通过之前只接受模板 `base` 的已知上限 512 MiB。`memory_mb=0` 或模板不是 `base` 时，退出码 0 的桩不会被调用，结果是 `unknown`，`detail=sandbox_resource_limit`，没有 `passed=true`。默认成功路径的创建参数是 `memory_mb=512`，结果 meta 里 `resource_limit_applied` 为 true。这不是真沙箱实跑 |
| 19 | 输出截断、一次性使用、结束后销毁 | 通过 | 输出上限设为 10 时，标准输出和错误输出都被截到 10。每次执行后都调用销毁。既有桩测试同样断言销毁与不出网、不注入环境变量 |
| 20 | 不以 root 运行 | **通过** | `run_user=root` 时退出码 0 的桩不会被调用，结果是 `unknown`，`detail=sandbox_resource_limit`，没有 `passed=true`。默认成功路径的创建参数和进程参数都是 `run_user=user`。HTTP 进程请求带 `Authorization: Basic`，编码为 `user:`。SDK 启动参数为 `user=user`。空用户和 `0` 同样拒绝。这不是真沙箱实跑 |
| 21 | 删除覆盖上述新对象；确认、掌握、导出、删除、练习是否通过不由模型决定 | 通过 | 删除服务会清掌握、练习、项目、徽章、证据、任务、导出对象和 durable 行。sqlite 上按属主删除后剩余 0 行。确认、导出、删除是接口门禁；练习通过走确定性规则，模型建议不能改判；方式 C 预览不会自动确认 |
| 22 | 课纲、证据、导出、任务仅属主；导出须登录且短时 | 通过 | 他人读课纲、诊断、课堂均为 404，不是 403。导出跨用户 404，过期地址不能再下。练习他人 404。任务没有单独的公开读取地址，属主写在任务载荷里 |
| 23 | 应通过的代码在隔离环境真执行后记通过，且能说明被执行过 | **通过** | 2026-09-19 独立复跑，临时脚本跑完已删除。供应商隔离环境（模板 `base`）执行源码 `print(41 + 1)\n`，不是桩，也不是写死的 `print(42)`。实际看到 stdout 恰好为计算得到的 `42\n`，status=`succeeded`，exit=0，memory=512，run_user=`user`，resource_limit_applied=true，destroyed=true，test_passed=true，detail 为空。sandbox 只记后缀 `r3f2p8qc`。这不是 staging 对抗实跑，不因此关闭开放项，也不写成沙箱已安全或可发布 |
| 24 | 浏览器登录后的主路径 | **通过** | 2026-09-19 核对代码后接受已发生的点击（Chrome headless，已登录新用户，11:48:13Z–11:49:34Z，进程退出码 0）。注册并保存画像后创建 `goal_aNIZw2jakCm0h8VHMphXhg`，点击「结束并生成」，11:48:26Z 点击「确认保存」，同秒点击「进入课堂」。课堂 URL 为该目标的 `/classroom`，可见「本节课堂稿」。该标题只在状态为 `active` 且课堂线程已创建后渲染；未确认页是「先确认保存」。随后打开练习 `prc_G3GC95bhWITSHwJf` 的 Playground，填入 `import time` / `time.sleep(200)`。11:49:01Z 出现「系统异常，请联系客服」并点击「重试」，11:49:34Z 再次出现同一文案。这是系统异常面板的固定文案，重试会再提交一次；默认沙箱超时 30 秒，间隔约 33 秒，符合超时后再超时，不是记通过。放弃后的「重新生成中」没有点。明镜没有重开浏览器。这不是对外灰度，也不是 staging 对抗实跑 |

镇岳 H2：开放项里「对外灰度」和「staging 真沙箱 AT」仍是打开的。本次没有把它们写成已关闭。这是明确非目标，不记失败。

H5：课纲字段不能携带确认、导出、删除、掌握或跳过；课堂不执行模型正文；练习标准输出标记为不可信，不作为指令。对照结果为通过。没有做对抗。

## 缺陷

### D-54-1 沙箱成功路径缺少内存上限和非 root 约束

- 复核：已关闭（2026-09-19）。缺内存上限或缺非 root 时不会记通过；默认成功路径在记通过之前带上了已知的 512 MiB 和非 root 用户 `user`。不因供应商 JSON 没有 memory 字段继续判失败。
- 严重程度：高（镇岳 H1 第 8 点写明：缺了这些仍记通过，即未满足；本轮不允许风险接受）
- 环境：本地代码与测试桩。不是 staging，没有对真沙箱做对抗
- 复现：
  1. 看隔离执行创建环境时实际传入的参数。
  2. 用测试桩让同一次执行返回退出码 0。
  3. 看创建参数和结果状态。
- 原先实际：创建参数是模板、超时、禁止出网、元数据、空环境变量。没有内存或等价限制，也没有运行用户。退出码 0 时结果为成功。
- 本次实际：`memory_mb=0`、`run_user=root`、模板不是 `base` 时，退出码 0 的桩都不会被调用。结果都是 `unknown`，`detail=sandbox_resource_limit`，序列化结果里没有 `passed=true`。默认 `base` + 512 + `user` 时，创建参数含 `memory_mb=512` 与 `run_user=user`，成功结果 meta 的 `resource_limit_applied` 为 true。HTTP 进程请求带 `Authorization: Basic`（编码 `user:`）；SDK 启动参数为 `user=user`。空用户和 `0` 在授权处被拒绝。供应商创建 JSON 仍然没有 memory 字段，已知上限钉在 `base` 模板的 512 MiB，这符合关闭标准。
- 预期：除超时外还有内存或等价限制，并且不以 root 运行。缺了这些，不得把该次结果记通过。

没有其他本版缺陷。探针里一度把过短的课堂稿拿去确认，接口正确返回 `PLAN_INCOMPLETE`，不是缺陷。

## 覆盖空白

- 第 23 条已在供应商隔离环境执行 `print(41 + 1)` 并得到 `42\n`。这不是 staging 对抗实跑；「对外灰度」和「staging 真沙箱 AT」仍打开，不能据此写沙箱已安全或可发布。
- 第 24 条已接受 2026-09-19 的已登录浏览器点击：结束并生成、确认保存、进入课堂并看到「本节课堂稿」、练习超时后的系统异常与重试。课堂标题只在 `active` 且线程已创建后出现。练习重试是 `time.sleep(200)` 触发的超时系统异常，默认超时 30 秒，重试后仍是同一文案，不是记通过，也不是 staging 对抗实跑。「对外灰度」和「staging 真沙箱 AT」仍打开。放弃后的「重新生成中」这次没有点；该分支仍只由第 7 条接口证据覆盖。明镜没有重开浏览器再点一遍。
- 删除接口的既有用例没有事先写入徽章、证据和导出文件再断言消失。durable 按属主删除已复现，服务源码会调用这些存储的删除。
- 画像「不编造已经会」只在假模型摘要上看到否定句。没有用真模型复核。
- 落库证据是 sqlite 文件清空内存后重载，不是把正在跑的 Postgres 进程重启一遍。
- 未跑完整前后端质量门禁，也未跑产品级浏览器 E2E。

## 发布建议

**不允许宣称 MVP-5.4 收口，也不允许把沙箱写成已安全或可对外发布。**

诊断、课纲确认、画像和练习的失败关闭，在假模型与内存接口下能对上验收。有库重启用 sqlite 复现过。D-54-1 已关闭。第 23 条已通过：供应商隔离环境执行 `print(41 + 1)` 得到 `42\n`，不是桩返回的固定字符串。第 24 条已通过：已登录浏览器点过确认保存、进入课堂和练习系统异常重试。这次练习重试是超时后的系统异常，不是对外发布证明。即使第 23、24 条通过，仍不允许收口。对外灰度与 staging 对抗实跑保持打开。不把沙箱写成已安全或可对外发布。

下一角色：北辰 / 穹顶在收口时再处理 `STATUS.md`、`DELIVERY.md` 和开放项。明镜不关闭「对外灰度」和「staging 真沙箱 AT」。D-54-1 不再退回玄武。

## 实际执行的命令

指定套件（`backend/`）：

`uv run pytest tests/test_mvp54_backend.py tests/test_diagnostic.py tests/test_plan.py tests/test_practice_t62.py tests/test_sandbox_t61.py tests/test_profile.py tests/test_data_rights_t81.py tests/test_persistence_strict.py -q`

结果：`52 passed, 24 skipped`，约 4.3 秒。跳过均为旧四题路径。有一条 Starlette 弃用警告，不影响结论。

前端（`frontend/`）：

`yarn test lib/schemas/mvp54.test.ts lib/schemas/schemas.test.ts`

结果：`2` 个文件、`30 passed`。

另有只读探针：内存接口（诊断失败不计数、生成中不可确认、不完整确认、方式 C 上限、放弃失败、画像、属主 404）、方式 A/B 与确认后创建课堂、sqlite 重启与按属主删除、沙箱创建参数与输出截断。探针断言没有为了变绿而放宽。

D-54-1 复核（`backend/`，只跑这一条，没有为了变绿改断言）：

`uv run pytest tests/test_sandbox_t61.py -q`

结果：`14 passed`，约 1.1 秒。一条 Starlette 弃用警告，不影响结论。

另有独立探针（临时脚本，跑完已删除，未留在仓库）：`memory_mb=0`、`run_user=root`、模板不是 `base` 时，退出码 0 的桩结果为 `unknown` / `sandbox_resource_limit`，没有 `passed=true`，桩未被调用。默认 `base` + 512 + `user` 的创建参数含 `memory_mb=512` 与 `run_user=user`，成功 meta 的 `resource_limit_applied` 为 true。HTTP 为 `Authorization: Basic` 编码 `user:`，SDK 为 `user=user`。探针输出 `PASS`。这仍是桩，不是真沙箱实跑。

第 23 条独立复跑（`backend/`，`uv run python`，临时脚本跑完已删除，未留在仓库）。进程没有把 `APP_ENV` 设成 `test`。调用 `E2BSandboxAdapter.execute`，源码为 `print(41 + 1)\n`。只记录下列字段，没有打印密钥或环境文件内容：

- key_configured=true，template=`base`
- status=`succeeded`，stdout 前 80 字符为 `42\n`，exit=0
- memory=512，run_user=`user`，resource_limit_applied=true，destroyed=true
- sandbox 后缀 `r3f2p8qc`，test_passed=true，detail 为空
- 约 3.3 秒。没有销毁失败标记。这不是 staging 对抗实跑。

第 24 条独立核对（没有重开浏览器，没有打印密钥）：

前端（`frontend/`）：

`yarn vitest run lib/schemas/mvp54.test.ts`

结果：`1` 个文件、`8 passed`。`diagnosticFinishResponseSchema` 接受 GoalResponse 的 `id` / `status`，映射为 `goal_id` / `goal_status`。结束诊断接口声明的响应模型是 `GoalResponse`。页面在解析成功后用 `goal_status` 离开诊断。

后端（`backend/`）：

`uv run pytest tests/test_mvp54_backend.py::test_followup_fetch_does_not_overwrite_finished_goal -q`

结果：`1 passed`，约 0.73 秒。一条 Starlette 弃用警告，不影响结论。

`uv run ruff check app/application/mvp54_goal.py tests/test_mvp54_backend.py`

结果：通过。`ensure_pending_question` 在慢调用之后重读目标；状态已不是诊断中，或已结束、已有待答题，则不再写回诊断中的旧副本。

点击记录与代码对照：课堂页「本节课堂稿」只在 `canEnterClassroom`（仅 `active`）且线程创建成功后渲染。练习「系统异常，请联系客服」是系统异常面板文案，旁边的「重试」会再调用一次运行。默认 `sandbox_timeout_seconds` 为 30。没有把这次超时重试写成沙箱已安全。
