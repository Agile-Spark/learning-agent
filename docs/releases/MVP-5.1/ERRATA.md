# ERRATA · MVP-5.1

本目录为冻结快照；勘误仅记于此，不改写原 specs。

| 日期 | 项 | 说明 |
| --- | --- | --- |
| 2026-09-18 | Compose 主路径 | MVP-5.1 文档（W3 runbook / 本地 Compose 规格 / 根 README 当时口径）以 `docker compose up postgres redis` 为完整运行主路径。自 **MVP-5.2 H3-a** 起，签字依赖改为宿主 `.env` 真 PG/Redis，**禁止** Compose 起库当验收路径。现行操作见根 `README.md`、`docker-compose.yml`、`docker-compose.deps.yml`（deps 可选 ≠ H3-a）与 [云舟提案](../MVP-5.2/specs/云舟-MVP-5.2-Compose拆分与H3a对齐提案.md)。W3 Path B 历史冒烟结论仍有效，但**不得**再当作 H3-a 签字步骤。 |
