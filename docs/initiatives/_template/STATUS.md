# STATUS · <MVP-x.y 或主题>

| 字段 | 值 |
| --- | --- |
| 版本 | MVP-x.y |
| 状态 | `draft` \| `in_review` \| `in_progress` \| `ready_to_ship` \| `shipped` |
| 负责人 | |
| 开始日期 | |
| 目标一句话 | |

## 状态含义

| 状态 | 含义 | 目录用途 |
| --- | --- | --- |
| `draft` | 草案，未正式评审 | 可随意改 |
| `in_review` | 待评审 | `reviews/` 收集意见 |
| `in_progress` | 已准入开发 | 增量回写 `baseline/` |
| `ready_to_ship` | 工程收口，待写交付说明 | 准备迁入 `releases/` |
| `shipped` | 已迁入 releases | 本 initiative 目录应清空或删除 |

## 收口检查

- [ ] 已实现 / 未实现写入 `releases/<ver>/DELIVERY.md`
- [ ] 过程规格迁入 `releases/<ver>/specs/`
- [ ] 联评/评审迁入 `releases/<ver>/reviews/`（如有）
- [ ] 开放项回写 `baseline/architecture/OPEN-ITEMS.md`
- [ ] `releases/<ver>/README.md` 写入 commit 指针
- [ ] 本目录清理或删除
