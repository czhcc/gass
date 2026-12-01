# 第六阶段开工阻塞专项适配第二次独立验证

**结论为 FAILED。候选 `8f647d8bc9c91030c47b0c6b8add08f3d87a8dcc` 不具备登记为新可信门禁版本的条件。** `S6-PREFREEZE-001` 和 `S6-34` 历史只读证据缺口已关闭。`S6-PREFREEZE-002` 的原始反例已修复，已批准的 SSE 重连证据仍可绕过核验，该项保持开放。原可信 v2 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc` 继续有效，第六阶段正式开工保持阻塞。

## 对象、批准和留存

- 2026-12-01（Asia/Shanghai）在 Windows 隔离环境执行。修复候选为 `8f647d8bc9c91030c47b0c6b8add08f3d87a8dcc`，交付登记为 `d0f5ce9ee45b841772b12b76b7dd9c9f167d7b38`，首轮失败候选为 `82ac18503f4df0e7beedb76808ed97e727684538`，实际产品使用已登记基线 `e5f717dd6725715609748ae30c9f5a715531c103` 的业务源码。逐字节核对 18 个受保护 Git blob，7 个保护文件发生获审调整。另有隔离浏览器驱动变动。工作区起始仅有未跟踪的 `.idea/`。 [候选与范围核对](target/input-scope-audit.json) · [修复报告](../pre-freeze-resolution-repair-01/report.md)
- 依据原专项方案、负责人原批准、本轮补充复验要求、V3.1 指南及 AGENTS.md。逐项核对原批准方案、第一轮报告、证据索引和全部 **773** 份首轮文件的 SHA-256。原反例驱动、事实审计和支持脚本与原索引一致，旧候选和新候选各自用新隔离运行执行。首轮目录及证据原样留存。 [获批方案](../pre-freeze-resolution.md) · [批准](../pre-freeze-resolution-approval.json) · [首轮报告](../pre-freeze-resolution-review/review.md) · [首轮索引](../pre-freeze-resolution-review/evidence-index.json)

## 原样反例与缺陷状态

| 检查 | 旧候选实际结果 | 修复候选实际结果 | 状态 |
| --- | --- | --- | --- |
| S6-PREFREEZE-001 · 同一逻辑观测点的 REST 时间错误 | 把真实采集的 REST 模拟时间改为另一个有效数字，独立快照保持原值。真实 CLI 误退出 0。 | 同一原始脚本执行，新候选退出 1。诊断为 `product REST state differs from its independently observed logical point`。 | **已关闭** |
| S6-PREFREEZE-002 · SSE 送达顺序和重连 | 只交换同一连接两条真实事件的 CDP 到达序号。真实 CLI 误退出 0。 | 原反例退出 1，诊断为 `SSE event arrival or connection authority differs from observation`。另有同项获批重连对照被误放行，见下。 | **MAJOR 保持开放** |
| S6-34 · 历史只读证据缺口 | 审计确认真实 POST 推进状态，旧浏览器及转发清册只包含 GET。 | 真实隔离窗口有完整 API 清册和独立数据库前后观测。真实 POST/405 进入清册，完整 CLI 退出 1。跨源流量、缺清册条目、模型计数变更也被拒绝。 | **证据缺口已关闭** |

[旧候选原样结果](target/old/independent-rerun-results.json) · [新候选原样结果](target/independent-rerun-results.json) · [旧版历史只读取证审计](target/old/independent-product-observations.json)

## REST 逻辑观测点、真实浏览器及 JVM

- 独立启动从修复候选构建的真实 GASS JAR。使用正常认证和现有事件驱动接口创建只能读图谱的本地 Mock 场景，提交定时事件并通过产品接口两次推进。在 REST 前后用受保护的 SQLite 读取取得同一逻辑观测点。图谱版本始终为 0，模拟时间从 0 推进到 11，实体及关系一致，实际持久事件链支持本次推进。校验接受合法正例，拒绝同观测点改时间、前后取点不稳定、丢失推进事件和分支身份错误。 [真实状态与事件](target/clock-live/clock-proof.json)
- 完整真实产品隔离 CLI 实际退出 `0`，状态为 `PASSED`，`executionMode=infrastructure`，`nextStageAllowed=false`。确认 5 项样例检查、3 条实际命令、23 份已绑定证据。Chrome 匿名和错会话对照为 401，真实认证为 200。两个独立导航及同文档操作有各自有效边界，显式共享引用原窗口。独立进程实际取得证据，CLI 原报告中的自动样例会话名保留。 [真实产品 CLI](target/product-live/cli-positive.json) · [浏览器和 JVM 实测摘要](target/independent-runtime-summary.json)
- 双 JVM PID 50612 和 51188 使用同一 SQLite 的设备及 inode。第一个 JVM 中注入的 Action 收据写入故障返回 500，前后状态及收据一致。第二个 JVM 重新认证，同键重试及幂等重放各返回 200，只有一个已接受收据。 [原始 JVM 采集](target/product-live/stage6-jvm-recovery/capture.json)

## SSE 传输与未关闭的重连证据

正常窗口的原生 SSE 在同一连接上按持久事件序号和 CDP 到达顺序递增，原始倒序负例被拒绝。获批的主动注入使用同轮真实事件 112、113，浏览器观察到 113、112、113，随后代理断开，Chrome 使用 `Last-Event-ID: 113` 重连。新连接连续收到 114～147，DOM 去重且顺序一致。将注入标识改为未获批准时拒绝。 [原生及注入实测](target/independent-runtime-summary.json) · [首次独立对照](target/browser-controls.json)

**S6-PREFREEZE-002 保持开放的原因。** 以该次真实场景为起点，保留所有帧、请求和浏览器证据，重算命令采集与证据索引摘要。三项独立对照按表执行并再复跑一次，结果一致。

| 对照 | 预期 | 实际 |
| --- | --- | --- |
| 保留断开观测，重连游标 113 改为 112 | 拒绝 | CLI 退出 1，明确指出未从最后送达的事件重连 |
| 删除已批准断开场景的 `disconnectAfterFault` 观测 | 拒绝缺失证据 | CLI 退出 0 |
| 删除同一断开观测，再将已记录的重连游标 113 改为 112 | 拒绝错误恢复位置 | CLI 退出 0 |

`verify_delivery` 只在 `disconnectAfterFault` 为真时设置待核对的恢复游标。已冻结的主动注入并重连场景无需提交该观测即可跳过实际游标一致性比较。真实第二连接的第一帧仍为 114，因而仅核对「帧序号大于游标」不能发现错误。三项都沿用真实隔离样例，误放行报告仍有 `nextStageAllowed=false`。 [重复实测](target/browser-controls-repeat.json) · [错误游标原始差异](target/browser-controls-repeat/wrong-reconnect-cursor-with-missing-disconnect-inputs/difference.json) · [真实误放行报告](target/browser-controls-repeat/wrong-reconnect-cursor-with-missing-disconnect.json)

## 历史窗口实测

正例选择真实历史位置 1，浏览器回放响应、独立后端回放和 DOM 对账一致。记录 16 条业务 API 请求和 5 条同源静态请求，API 请求与独立代理账本逐项对应。窗口前后状态、运行位置、事件号、任务队列、收据和持久调用记账一致。模型请求计数保持 36，外部查询计数保持 0。另一轮由真实浏览器发 POST，实际收到 405。虽然数据库前后仍一致，完整 CLI 识别到写请求并退出 1。清册缺失、跨窗口、跨源及模型记账变化也拒绝。 [正反例观测](target/independent-runtime-summary.json) · [真实 POST 的拒绝报告](target/product-write/cli-history-write-rejected.json)

## 原有保护、累计回归和覆盖

- 两层冻结实现及原审批、基线、V3.1 指南、AGENTS.md 和草案均与首轮固定 Git 字节一致。完整 CLI 验证外部负责人审批、第一层引用、第二层审查摘要、登记时序和 v2 版本。缺失、候选目录自报、角色错误、摘要篡改及降级均拒绝。保持 154 项检查、358 条原关联、65 个变体及 151 项最低覆盖。对 151 项逐项移除，均被拒绝。 [全量原样对照](target/independent-rerun-results.json) · [逐项范围证据](target/input-scope-audit.json)
- 首轮以前的七个原独立反例在固定历史候选重现，原可信 v2 全量对照重跑通过。修复候选的旧隔离 CLI 正例和 26 个反例通过，实际单导航负例退出 2。对本候选重跑独立环回 LLM/MCP、无 runtime 状态、无关测试证明，用例均符合预期。 [原历史反例](target/old-exact.log) · [可信 v2](target/trusted-v2.log) · [本候选协议反例](target/protocol-observer-controls.json) · [本候选无 runtime 对照](target/formal-state-controls.json)
- 门禁组合 85 项通过，其中原 81 项保留，新增 4 项。实际 Maven 全量 175 项、Spotless、架构检查、Vitest 前端 86 项和生产构建均通过。两边前端使用与候选同一锁文件的本机已安装依赖。Maven 日志保留测试输出临时文件告警，JUnit 原始 XML 确认零失败、错误和跳过。 [门禁](target/units.log) · [Maven](target/maven-meta.json) · [前端 JUnit](target/vitest.xml) · [架构](target/architecture.log)
- 阶段 1～5 原门禁和当前历史分支复跑 11 份正式报告，结论一致。正式通过总数保持 31、46、60、79、100。三份历史证据按原摘要恢复精确字节重放。23 份历史独立 Java 夹具运行 19 套、59 方法，覆盖原 53 个冻结方法。两侧历史浏览器各 9 项通过，并发各见 200/409 和一次提交，三个历史运行同库重开无差异。两侧真实 HTTP 各 16 个查询观测核验，差异为 0。 [历史门禁](target/historical-replays.json) · [历史 Java](target/historical-java-results.json) · [历史运行](target/historical-runtime.log) · [历史浏览器](target/historical-browser.log)

## 准入

候选整体 **FAILED**，审批保护与真实产品正链仍成立。待重连证据与游标一致性问题完成修复并通过独立复验后，方可由负责人确认新的可信 SHA 和保护摘要。6A 开工还需重新登记基线、完成第一层契约批准与冻结、明确开工授权和真实服务适用性及预算决定。本轮没有改动候选代码、原始预期、正式冻结和首轮记录。验证证据均位于本轮隔离目录。 [证据索引](evidence-index.json)
