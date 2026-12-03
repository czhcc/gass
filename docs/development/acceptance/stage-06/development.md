# 第六阶段第一次正式独立验收交接

状态为 **READY_FOR_FORMAL_REVIEW**。本报告登记冻结输入、正式候选和执行方式。准入由独立验收和后续负责人决定。

## 版本与审批

| 记录 | 实际值 |
| --- | --- |
| 阶段、轮次、分支 | `stage-06`，`reviewRound=1`，`feat/stage-06-task-agents-workbench` |
| 正式业务基线 SHA | `5f516fb155353dcd02ff1ec3d6d8c4fca97e3f11` |
| 第一层原冻结提交 | `78c45813ef1f356bf915c3d1df851342fb5952f0` |
| 第一层原冻结 SHA-256 | `0005ce0841a1203755946da300cc2b2e3a014c09b54c2ed39dc8c0eee51dfcc4` |
| 实际业务开工 | `2026-12-01T15:56:18+08:00` |
| 本轮负责人批准的实际记录时间 | `2026-12-03T09:57:14.374+08:00` |
| 第二层实际冻结时间 | `2026-12-03T10:00:43.351+08:00` |
| 第二层冻结 Git 提交 | `63a575bb015af80134cb2979f6bd3532823adbe1` |
| 修订第二层 `revised-acceptance.json` SHA-256 | `a1e7bf08177fa11bebfa509f3093156706b54336130aeae468d326741edc8ba3` |
| 配套协议 `revised-acceptance.md` SHA-256 | `d85cd6406ad21e3ec98aee7611e001bd8204842cef4902145573edff0c510b09` |
| 批准时的执行草案 SHA-256 | `fc990338676312558ecd74edfd2256f830f33fa09ac1601f37ce52951dea8d73` |
| 原门禁兼容镜像 `check-manifest.json` SHA-256 | `ff886ea3c7188c0a139722d8f5fb3d7f903e03cf98738e348cce16003955fa21` |
| 正式候选完整 SHA | `42d4ac9218f1a16a832adc460f6266c5cb8c93b9` |
| 正式候选提交和登记时间 | `2026-12-03T10:02:13+08:00`，`2026-12-03T10:03:59.260+08:00` |

批准时间为收到本轮批准后的首次本机带时区记录。负责人批准记录同时保留候选仓库外副本，独立 Reviewer 应由独立来源取得 `revised-acceptance-approval-round-01.json` 并核对 SHA-256 `001fbe5c9a641f0b4ac00f3110e254b37f78d740e3f39b83a48aa03e81893aab`。本机仓外副本位于原可信工具导出目录的同级 `gass-stage6-revised-owner-approval` 目录。冻结提交保留原根清单草案的逐字节快照，后续登记只引用冻结提交。两份指南以 Git 原字节核验。批准范围、原始有限修订和全部时序见登记记录。[负责人批准](revised-acceptance-approval.json) · [冻结记录](revised-acceptance-freeze.json) · [候选登记](candidate.json) · [契约摘要](revised-acceptance.bundle.sha256)

## 候选一致性

候选在独立本地检出中核对了全部跟踪和未跟踪路径，状态为空。开发检出保留原有未跟踪的 IDE 配置。候选与准备提交 `a09f5284e6a1021864ac866e9accf38329d1557f`、归档提交 `8e51324a314fd584958fc63e72f0c86c5b62de72` 的后端、前端、脚本、夹具、Docker 和开发输入均逐 Git 树一致。相对准备提交有 84 个验收、证据或进度文档变更条目，相对归档提交有 10 个冻结或候选引用文档变更条目。逐文件清单已登记。[候选差异](candidate.json#preparedBusinessTreeMatch)

## 按冻结映射执行

冻结范围包括 **154 项检查，151 项适用，3 项原批准不适用，358 条验证关联和 65 个场景变体**。根据每项和每条关联的冻结映射执行 **123 项 A 类**及 **28 项 B 类**。B 类检查中列出的 A 类义务也要完成。三项原批准不适用为 `S5-C01`、`S6-C01` 和 `S6-C02`，分别核对原负责人批准、保留原检查和关联，真实外部服务不计入本轮。确定性 Mock、AgentScope SDK 本地协议、本地 MCP、安全回归和历史累计均按冻结定义执行。[A/B 执行映射及命令](revised-acceptance.json) · [原批准适用性](check-manifest.json) · [工作目录、参数和夹具摘要来源](finalization/check-manifest.draft.json)

| 执行入口 | 已冻结命令、夹具和最低证据 |
| --- | --- |
| 工程与原样回归 | 在冻结的工作目录执行 `mvn -B test`、`mvn -B spotless:check`、`pnpm install --frozen-lockfile`、冻结的 Vitest JUnit 输出命令及 `pnpm build`。历史累计依定义恢复原有源夹具并运行 `python review-fixtures/stage-06/run-historical-proof.py`，保留完整 XML、命令元数据、日志及逐项原始证据。 |
| 请求、权限与受管恢复 | `python review-fixtures/stage-06/run-reviewer-request.py`、`python review-fixtures/stage-06/run-reviewer-request.py authority`、`python review-fixtures/stage-06/jvm-recovery.py`。按冻结的 A/B 断言分开记录自动结果与真实故障恢复，B 类须保留同一次 Chrome、两真实 JVM、同一 SQLite、相同运行及原始 SSE、状态和收据。 |
| 工作台、设备和空图 | `node review-fixtures/stage-06/browser.mjs workbench` 和 `node review-fixtures/stage-06/device-e2e.mjs`。按冻结窗口及设备状态对照运行。空图两窗沿已验证的 `empty-run-review.py`，用新构建 JAR、dist、独立 Chrome 和 SQLite。记录真实 HTTP、原生 SSE、DOM、AX、截图和持续状态，受控未知事件标注注入来源。 |
| B 类逐项判断 | 每条断言记录实际命令、输入、独立预期、候选 SHA、环境、隔离执行身份、时序、退出码、原始证据和 SHA-256，以及 Reviewer 身份、依据与结论。对照真实业务步骤、身份和持久效果。无执行、缺证或冲突均按冻结规则判定。 |

前端 JUnit 命令、全部 47 份冻结验证定义、套件和夹具以机器可读执行契约和其引用为准。重新执行需在正式候选的隔离工作区完成。准备归档仅供复现和对照。[空图驱动及原始证据](finalization/evidence/empty-graph-preparation/index.json) · [工作台、设备与恢复夹具证据](finalization/evidence/revised-execution/index.json) · [配套执行协议](revised-acceptance.md)

## 原门禁及正式准入

独立导出的可信工具为 `765aab0c495d0f27be3e922d81f5ab8e9d3af625`，校验 18 个保护文件并从仓外核对原第一层和可信工具批准，分别提供给 `GASS_STAGE6_BUSINESS_APPROVAL` 与 `GASS_STAGE6_FINALIZATION_APPROVAL`。辅助取证版本为 `f8ac9272541f02c22723c261842bef182a02de40`，独立核对其登记的保护摘要。行尾转换可能改变指南工作区摘要，旧门禁的隔离预检从候选 Git blob 还原精确字节后对账，隔离 Git 索引与候选没有内容差异。[可信工具登记](finalization/trusted-migration.registration-03.json) · [辅助版本摘要](finalization/trusted-migration.proposal-04.json)

原工具命令为 `python <仓外可信工具>/stage_gate.py --stage 6 --attempt 1 --repo <隔离检出> --trusted-infrastructure-sha 765aab0c495d0f27be3e922d81f5ab8e9d3af625 --report <独立原门禁报告>`。原冻结前真实报告为 `BLOCKED`、退出 `2`、`nextStageAllowed=false`。登记预检在隔离候选中保留同样的实际状态，原因为缺少第一次独立验收的 `attempt-01/result.json`。该预检是冻结和登记的输入核对，原输出保存在仓外，SHA-256 为 `b8e75dcfd6d3814dd0dc3591d70a1b58cb5e5d2968d12ec69a56fc9eacdca2e4`。[原历史输出](finalization/evidence/empty-graph-preparation/original-gate.json) · [登记预检记录](candidate.json#originalStageGateRegistrationPreflight)

独立 AI Session 核对审批、冻结、候选顺序及两层摘要，执行全部适用 A/B 义务，另行保存当轮原门禁的实际输出。在 `attempt-01/` 交付独立审查报告、逐项结果和证据索引。仅在 **151 项适用检查全通过**、三项不适用批准有效且无开放 BLOCKER/MAJOR 时可提出准入建议。最终由负责人在独立报告之后另行批准。
