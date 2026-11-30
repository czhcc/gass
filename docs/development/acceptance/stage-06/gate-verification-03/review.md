# 第六阶段 Stage Gate 基础设施第三次独立验证

**结论为 PASSED。允许候选 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc` 纳入第六阶段正式开发基线。** `S6-GATE-INFRA-001` 已关闭，`S6-GATE-INFRA-002` 和 `S6-GATE-INFRA-003` 无回归。隔离样例的实际 Stage Gate CLI 退出 `0`，`executionMode=infrastructure`，`nextStageAllowed=false`。该结果适用于门禁基础设施。正式开发基线登记、业务清单审批及业务验收仍按各自流程执行。

## 候选、批准与独立信任起点

- 2026-11-30（Asia/Shanghai）在 Windows 11 上验证。候选为 `docs/stage-06-gate-adaptation-plan` 分支已登记的提交。起始工作区已有 `PROGRESS.md` 改动、未跟踪的 `.idea/` 和第二轮报告目录。验证使用隔离检出，并直接从候选 Git 对象按二进制导出 13 个受保护文件，与修复交付登记逐项比对 SHA-256。相对原 V3.0 起点 `c82a7d4f33de27acfe97b47ef28ee2d749ac4e0d`，业务源代码和阶段 1～5 验收目录的 Git 内容一致。 [修复登记](../repair-02/report.md) · [独立输入核对](target/first-two-review-audit.json) · [源码与架构核对](target/source-architecture-review.json)
- 按 `AGENTS.md`、两份 V3.0 指南、原批准适配方案 1.1 和专项方案 1.1 执行。适配方案获批 Git blob SHA-256 为 `f670eb9ddbb944b37bf4fa965bd8b8e5a550e02cdfd690add6beb86d0ef19a5f`，批准记录摘要为 `896baa76f1903ff10539a6dc2f03fa9f3a1c56c58fab736233c82ecea9a2c398`。专项方案 1.0 和 1.1 的 Git blob 摘要分别为 `df5255866ea6b026c5cb27395c79cb5b2b8a55fb3ac81ce88d01ee3cedcbf35c` 和 `4fb653f95f3dbfb08b9175415fba8c89338d87a53701df6f084ae0648317e1a1`，与 2026-11-30T16:09:59.6571904+08:00 的补充批准一致。 [原批准](../gate-adaptation-approval.json) · [专项批准](../evidence-validation-redesign-approval.json) · [专项方案](../evidence-validation-redesign.md)
- 核对前两轮报告、证据索引及全部 773 份原始证据的 SHA-256，首轮 274 份、第二轮 499 份。专项方案链接的复现归档提交 `7e886460b95563bab8a82645657339c8d80b12b8` 在本地 Git 对象库不可用。本轮从两轮现有原始证据索引取回原样夹具，执行前逐份比对索引摘要，再用各自失败候选的精确 Git blob 运行。前两轮报告和原始证据均已保留。 [首轮](../gate-adaptation-verification.md) · [第二轮](../gate-verification-02/review.md) · [夹具核对](target/prior-inputs-and-fixtures.log)

## 源码审查

`stage_gate.py` 负责冻结输入、候选及祖先、总体结论与工具信任起点，阶段 6 由 `stage6_gate.py` 核验实际执行记录、资产与 Reviewer 引用。独立执行的门禁和注册规格按批准范围固定；修改通过条件、采集逻辑、测试、注册规格或候选自报信任均触发拒绝。原有阶段入口继续使用历史语义。

`stage6_gate.py` 的 `verify_content` 在命令身份和资产核验之后调用，类型化分派独立于是否配置受管 runtime。浏览器和 JVM 使用采集上下文完成运行对账。无受管 runtime 的累计回归使用当前命令日志中的结构化测量，与状态轨迹及冻结的夹具、套件、用例、字段绑定。逐条断言对照已验证事实和 Reviewer 引用，核验同一次执行、匹配的场景或阶段、类型和原始观测。正式累计回归受保护注册限制为业务状态规格，最小 SQLite 收据样例仅适用于基础设施模式。

`capture_stage6.py`、`stage6_browser_observe.mjs` 与 `stage6_observe.py` 负责采集实际进程、构建、隔离库、浏览器、状态和协议观测。受管浏览器区分独立导航和冻结时显式授权的共享关系。Reviewer 独立确认冻结预期与业务语义、夹具覆盖及问题状态。审查涵盖 `stage6_evidence.py`、测试文件、命令注册和隔离样例变动。 [固定工具摘要](target/pinned-tool-exports.json) · [架构和范围](target/source-architecture-review.json)

## 完整隔离 CLI 与专项对照

独立会话从隔离 Git 候选、样例基线、冻结草案、批准、最终清单、前五阶段通过记录出发，通过真实命令采集生成证据，再以精确导出的 Stage Gate CLI 读取实测索引及签署结果。实际退出 **0**，状态 **PASSED**，通过 7 个隔离检查、5 条真实命令并核验 40 份证据。临时样例候选 `8be63e958af6ae1edde9a67bec0f733c2a9afa8b` 的祖先包含本轮候选，样例内的信任 SHA、构建、夹具、观测、退出码和证据索引可以逐项追溯。 [CLI 报告](target/reviewer-cli-final/cli-independent-positive.json) · [命令、会话及观测](target/independent-cli-summary.json) · [冻结样例](target/reviewer-cli-final/sample-source/docs/development/acceptance/stage-06/check-manifest.json)

| 对照 | 实测结果 |
| --- | --- |
| 独立浏览器场景及合法共享 | 前两个独立 Chrome 场景有不同的导航 loader 和各自的 HTTP/SSE 引用，DOM、SSE 和 Java 后端状态一致；第三个场景按冻结的 `reuse` 共享第一场景证据并通过。另一次独立对照中，冻结路径与实测导航不一致，CLI 退出 1。 |
| 浏览器缺少独立执行或引用跨场景 | 另启真实浏览器，只做一次导航却申报两次，CLI 退出 2。第二场景引用第一场景的观测、缺 SSE、缺 DOM 对账或只有截图/普通响应的对照均拒绝。 |
| JVM 恢复与综合状态 | 从 JVM PID 52228 到 34732，隔离 SQLite 文件标识相同。首个 JVM 在写入后、提交前实际故障并回滚，重启后新收据仅出现一次。设备综合样例同时绑定浏览器与独立后端快照；伪造前后状态、移除故障或 SSE，以及旧构建、旧监听进程或换库均被拒绝。 |
| 无 runtime 的状态和断言 | 独立 SQLite 实测执行两个 JUnit 用例。两条冻结断言合法共享一条已测量收据时通过；非 JSON、空观测、非本轮状态、实测值不符、冻结值不符、引用另一个已经通过的 JUnit 用例，以及缺失支持资产均拒绝。 |
| LLM 和 MCP | 两种协议分别以独立环回服务完成真实采集。真实交易和冻结期望匹配时接受；普通 HTTP 声明、已观察但不满足冻结字段的交易，以及用 MCP initialize 支撑 read 均拒绝。实际联调私有供应商或业务 MCP 的条件留待正式阶段获批后执行。 |
| 正式版本下限 | 正式结构使用证据契约 v2。缺失、v1、未来版本或字符串 `"2"` 均实际由 CLI 退出 1。正式入口拒绝隔离样例。注册规格和保护文件被改动时拒绝。 |
| 总体一致性和 Git 字节 | 总体 JSON 与 Markdown 冲突、总体 FAILED/BLOCKED、总体缺失或重复，以及明细失败或开放 MAJOR 的对照均拒绝。候选不能自行指定信任依据，门禁、采集器、注册和测试的变更受保护。 |

[单导航真实 CLI](target/single-navigation/cli-single-navigation.json) · [状态对照](target/formal-state-controls.json) · [协议对照](target/protocol-observer-controls.json) · [浏览器及设备证据](target/reviewer-cli-final/stage6-browser/capture.json) · [JVM 采集](target/reviewer-cli-final/stage6-jvm-recovery/capture.json) · [正式版本矩阵](target/cli-matrix-results.json)

## 七个原始反例逐项复验

首轮五项在 `52b55444f9ae9874614b3f9d710200a2c764b85b` 原样重现错误接受，在第二轮候选 `e76a4f2a25e6d256308fbdaecd0162fe75872fd9` 重新执行原样对照，五项继续拒绝。第二轮两项在 `e76a4f2a25e6d256308fbdaecd0162fe75872fd9` 原样重现错误接受。新版按契约 v2 重建语义等价输入，内容对照重算相关摘要和索引，核验其在对应内容或结论检查处被拒绝。

| 原始反例 | 旧候选实测 | 本轮候选的 v2 实测 |
| --- | --- | --- |
| JSON 总体 FAILED，Markdown 与明细均通过 | 错误接受 | CLI 退出 1，总体结论冲突 |
| HTTP/SSE 文件没有实际观测 | 错误接受 | CLI 退出 2，缺独立 DevTools 观测 |
| JVM 无故障和应用状态内容 | 错误接受 | CLI 退出 1，恢复轨迹与独立观测不符 |
| 普通 HTTP 冒充 LLM | 错误接受 | 命令核验退出 1，缺与声明相符的独立协议交易 |
| 普通 HTTP 冒充 MCP | 错误接受 | 命令核验退出 1，缺与声明相符的独立协议交易 |
| 一次导航冒充两个独立浏览器场景 | CLI 错误退出 0 | CLI 退出 2，缺第二个执行边界；真实两次导航正例及合法共享均通过 |
| 无 runtime 的 `STATE_TRACE` 是非 JSON 占位文件 | 命令核验错误接受 | CLI 和独立命令核验均退出 1，状态不是有效 JSON；有真实测量的正例通过 |

[首轮原样内容反例](target/old-replay/evidence-control-results.json) · [首轮原样条件反例](target/old-replay/conditional-mock-results.json) · [第二候选拒绝首轮对照](target/previous-replay/repaired-original-controls.json) · [第二轮原样浏览器](target/previous-replay/boundary-two-cases.json) · [第二轮原样状态](target/previous-replay/regression-trace-boundary.json)

## 全量回归、原批准矩阵与历史兼容

结构矩阵 43 项、正式形状 CLI 拒绝用例 5 项、151 个最低覆盖 ID 逐一删除、真实样例内置 CLI 拒绝对照 26 项，结果均符合预期。核验覆盖 G-01～G-13、S6-01～S6-38、适用累计回归和已关闭缺陷，包含 E2E-I、E2E-N、E2E-O。核对 S6-C01 与 S6-C02 四种独立批准组合，拒绝无批准的条件变更。候选、基线、指南、冻结清单、重复 ID、`required`、缺失或失败的前置记录及候选祖先关系均有对照。禁止覆盖已有正式报告。另在独立真实 CLI 上跑了 7 项命令及资产拒绝对照，覆盖伪造日志、路径越界、缺测试套件或用例、失败、跳过和重试。实际运行绑定拒绝错误候选及复用旧证据。无效 CLI 参数由入口拒绝。成功结构的检查结果用于验证元数据规则，实际通过结论以隔离 CLI 为准。 [结构与条件矩阵](target/cli-matrix-results.json) · [正式 CLI 拒绝](target/full-cli-refusal-controls.json) · [151 项覆盖移除](target/matrix-verified/out/exhaustive-coverage-removal.json) · [命令及资产拒绝](target/reviewer-current-command-controls.json)

| 验证 | 执行与结果 | 证据 |
| --- | --- | --- |
| 后端全量 | JDK 21，`mvn -B -o -s <settings> test` 退出 0，175 项通过，失败、错误和跳过均 0 | [命令和退出码](target/candidate-maven-meta.json) · [日志](target/candidate-maven.log) |
| Spotless | `mvn -B -o -s <settings> -pl app,bootstart spotless:check` 退出 0 | [命令和退出码](target/candidate-format-meta.json) |
| 前端 | `pnpm install --frozen-lockfile --offline`、`pnpm test`（Vitest JUnit）及 `pnpm build` 均退出 0，14 个测试文件、86 项通过，失败和跳过均 0。构建有 Comparison 分块体积提示 | [测试](target/front-test-meta.json) · [JUnit](target/vitest.xml) · [构建](target/front-build.log) |
| 架构及依赖 | Python 源码范围核验、Java 模块方向及 `jdeps` 包依赖检查退出 0，模拟包无环，应用包无启动层依赖 | [架构](target/source-architecture-review.json) · [产物摘要](target/candidate-build-artifacts.json) |
| 门禁及采集全量 | Python `unittest discover` 组合 70 项通过，零失败、零跳过。覆盖原有 37 项、阶段 6 门禁 8 项、采集 7 项、证据 9 项、专项 8 项及阶段 5 架构 1 项 | [原有 37 项](target/legacy-gate.log) · [组合命令和退出码](target/all-stage-tests-meta.json) · [组合日志](target/all-stage-tests.log) |

阶段 1～5 使用各自冻结指南、清单、批准、候选、Git 门禁版本和可取得的证据，实际重跑 11 份正式门禁，再用当前历史入口复核，状态一致。正式通过数仍为 **31、46、60、79、100**，通过候选均为本轮候选祖先。阶段 1 的原始 BLOCKED 作为追溯前项核对。阶段 2 和 3 的首轮记录有三份路径后来指向新文档，已按原摘要从历史 Git 对象恢复，在隔离样例中复现原拒绝诊断。历史记录和冻结材料保持原样。 [历史输入](target/history-inventory.json) · [原门禁重放](target/historical-replays.json) · [当前历史入口](target/new-gate-historical-comparison.json) · [历史证据恢复](target/historical-evidence-recovery.json)

## 缺陷与登记

| 缺陷 | 严重级别 | 状态 |
| --- | --- | --- |
| S6-GATE-INFRA-001 · 证据内容充分性及匹配 | MAJOR | 已关闭。两轮原样反例、v2 等价反例与合法边界对照满足预期 |
| S6-GATE-INFRA-002 · 总体验收结论一致性 | MAJOR | 保持关闭 |
| S6-GATE-INFRA-003 · 保护文件 Git 字节核验 | MINOR | 保持关闭 |

没有未关闭的 BLOCKER 或 MAJOR。没有新增强制验收项。原始证据保存在本轮 `target/`，索引记录每份文件的路径和 SHA-256。样例中的 `attempt-01` 文件位于本轮隔离证据目录内。 [证据索引](evidence-index.json)
