# 玄武 · RELEASE-1.0 · 切片4 · IMP-5d API 短注（织梦对齐）

| 项 | 内容 |
| --- | --- |
| 日期 | 2026-09-23 |
| 前缀 | `/api/v2/classroom` |
| 存储 | **Memory facade**（可测）；**PG UoW 未接线**（ORM／0005 已有） |

## 路径（本波）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/threads/{id}/snapshot` | `last_seq`／`active_run`／`can_send`／`notices`／`recent_events` |
| GET | `/threads/{id}/journal?after_seq=&limit=` | 已提交 journal 增量（polling） |
| GET | `/threads/{id}/events?after_seq=` | SSE：`snapshot_hint`→回放→poll+heartbeat；**断开≠取消** |
| GET | `/runs/{id}` | status／outcome／`cancel_requested` |
| POST | `/runs/{id}/cancel` | Idempotency-Key+CSRF；queued→`cancelled`；inflight→`cancel_requested` |

## 织梦重进

1. `GET snapshot` → Store 以 `active_run`／`can_send` 为权威（禁本地乐观解锁）
2. `after_seq = last_seq` → journal 或 SSE 追事件
3. 停止：仅 `POST .../cancel`；`cancel_requested` **≠** 已停止（IX-C2）
4. T05：看 snapshot `notices`／journal `notice_code`（对话内投影，非仅 toast）

## 事件 envelope

`{event_id,thread_id,seq,type,schema_version,run_id,data}`；heartbeat 不推进 seq。
