# 场景专项 01 正式准入

2026-12-14，项目负责人在本次项目会话中针对第三轮通过候选明确签认 **APPROVED**。原文如下。

> 批准正式准入，合并并推送 main。

授权范围为设备故障第一批场景驱动建设，包括通用推演配置、业务连续性闭环、关联图与 SVG 流程图。此次决定仅覆盖本批准入及合并推送，未启动后续专项或新阶段。

| 核对项 | 记录 |
|---|---|
| main 基线 | `02ef7a901acd876e41ec67010b878b8bdd80aa02` |
| 第三轮独立复验候选 | `c0274e8d4591f8e61bf37a6657053d9fbec444c0` |
| GitHub 对应产品提交 | `45a6113adc84e3f55cc636725a05232a91424b7e` |
| 共同产品文件树 | `b6384dc8d62880a359f9eda1008fd6bfa9345b4a` |
| 开发分支交付提交 | `d322b2fbca628c23d65a01769040c945b0a01383` |
| 冻结清单 SHA-256 | `9b26cf3964fcd19c43e7e01996a242e29a84e19fb332df836d284ec979694a90` |

首轮与第二轮 FAILED，第三轮 PASSED。累计 10 项缺陷通过复验。保留各轮原结论。开发交付提交相对通过候选仅补充开发记录。准入归档亦只改文档。

[修复、自测、限制与各轮私有证据摘要](../../../acceptance/scenario-01/repair-report.md) · [冻结检查清单](../../../acceptance/scenario-01/check-manifest.json)

## 合并后回归

本地 main 从基线快进至开发交付提交，使用通过复验的同一产品代码执行下列检查，退出码均为 0。准入及回归记录只追加文档。生产构建仍有大分块提示。

| 目录 | 命令 | 结果 |
|---|---|---|
| backend | `mvn -o -B -ntp -DargLine=-javaagent:$MOCKITO verify` | 252 项，0 失败、错误或跳过 |
| backend | `mvn -o -B -ntp spotless:check` | 通过 |
| 根 | `python -B docs/development/acceptance/stage-06/resolution-evidence/architecture.py` | 通过 |
| frontend | `pnpm install --offline --frozen-lockfile`、`pnpm test --maxWorkers=3 --minWorkers=1`、`pnpm build` | 30 文件，147 项通过，构建成功 |
| frontend | `node /tmp/browser/run90.cjs`、`node /tmp/browser/report90.cjs`、`node /tmp/browser/graph90.cjs`、`node /tmp/browser/invalid90.cjs` | 按开发复跑说明分别载入仓库 browser、report、graph、invalid 脚本，使用新 SQLite、实际服务和 Chromium |
| 根 | `GASS_7B_COMPARABILITY_RUN=lateRelease90 OUTPUT="$PWD/../release-late" NODE_PATH=/tmp/browser/node_modules python -B review-fixtures/scenario-01/revocation.py` | 撤权后评价 2/0，兄弟支保持 3/1 |

同一切点 #48 创建对照分支 `ffe42faf-6161-425c-930b-665ece38a005` 和干预分支 `eb1f4049-5712-4e4c-b75c-c41b072b6ac1`。T3 运行流程数分别为 0 和 1，干预报告定位到 T3/v5 #37。低容量启用被拒，延迟两刻时累计停机两刻，关联图恢复后无关对象保持正常。非法 SVG 输入未新增运行或加载外部资源。
