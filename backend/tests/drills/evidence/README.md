# 证据包目录（IMP-7a 骨架）

按 [`明镜-阶段②-取证夹具计划`](../../../../docs/initiatives/RELEASE-1.0/specs/明镜-RELEASE-1.0-阶段②-取证夹具计划.md) **§4** 每条 TC／DRILL 最少字段填写。

## 目录约定

| 路径 | 用途 |
| --- | --- |
| `_TEMPLATE.md` | 单条证据空白模板（复制后改名） |
| `INDEX.md` | 本波挂载清单（夹具 ID → 自动化／缺口） |
| `<夹具ID>/`（后续） | 实测附件指针（日志摘录／指标／截图，脱敏）；**本波不建全量** |

## §4 字段清单（复制到每条）

1. 场景 ID／COND ID  
2. 环境（镜像摘要／入口）  
3. 前置勾选  
4. 步骤实际 vs 大纲  
5. 期望 vs 实际  
6. 证据附件指针（日志／指标／截图，脱敏）  
7. 结果：PASS／FAIL／BLOCKED  
8. 否决项是否触发（计划各节「否决」句）

## 交叉引用

- 云舟 IMP-7b 注入钩子：[`云舟-RELEASE-1.0-切片6-演练注入钩子.md`](../../../../docs/initiatives/RELEASE-1.0/specs/云舟-RELEASE-1.0-切片6-演练注入钩子.md)  
  - F2a：`LA_DRILL_REDIS_FAULT=notify`  
  - F2b：`LA_DRILL_REDIS_FAULT=session`  
  - 否决：整 Redis 容器停冒充 F2a  
  - 双开关／DRILL-R1：该文 §3／冻结附录 A  

## 本波状态

- **骨架已落**：模板 + INDEX + 可跑自动化挂载。  
- **结果列**：自动化行可记 `PASS（骨架）`；真机演练行保持 `BLOCKED`／缺口，**禁止**全表绿。  
- **MAP-15.2-09**：钩子文档已齐；进程内拦截未接线 → `BLOCKED`。
