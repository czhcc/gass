# 第六阶段开工阻塞专项适配第一次定向修复

第一次独立验证结论维持 FAILED，独立缺陷的关闭留待第二次专项验证。原可信门禁继续使用 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc`。本轮仅限保护后的产品证据采集和内容核验。 [原样复现](reproduction.md) · [测试矩阵](test-matrix.md)

## 定向修复

| 独立编号 | 实现 |
| --- | --- |
| S6-PREFREEZE-001 | 对真实代理 REST 响应前后，在受管 SQLite 中读取相同运行与父分支身份、持久事件位置和状态。两次独立读须稳定，REST 载荷必须在该位置精确一致。工作台窗口另核对窗口结尾的独立状态及事件位置。两点间若有推进，必须以相同运行的实际持久事件链对账。版本化快照只用于图谱版本的内容核验，允许同一图谱版本跨合法模拟时间推进。 |
| S6-PREFREEZE-002 | CDP 在消息到达时绑定原始请求、响应和 ordinal。门禁按原始相对顺序消费同连接事件，核对同源转发和窗口的会话标识、请求游标及持久事件。正常消息倒序、错运行、恢复游标错误、旧连接回流或会话标识不符均拒绝。明确冻结的异常场景使用原流真实事件做一次有限重复和乱序注入，真实浏览器重连后按实际游标完成后续重放，并核对 DOM 事件去重、顺序及完整恢复。 |
| S6-34 历史只读 | 在实际窗口开始前采集独立运行状态和队列，并记录 Chrome HTTP(S) 请求时序。业务 API 与独立转发账本逐项对账，保留被拒绝的写请求。正式历史位置联合独立回放响应和 DOM 选择验证。窗口结束后核对图谱、事件位置、队列、收据、模型计数及外部查询持久记账。空清册、错误边界、跨源 HTTP、存在业务写请求或实际副作用均拒绝。 |

会话关联只保存每次采集临时密钥生成的不可逆标识。记录保留接口方法、来源、路径、状态和用于回放/重连的数值位置。数据库中的队列和收据保留逐行摘要，原始凭证、数据库及浏览器环境不归档。基线只读实测验证本地 GASS 状态与持久记账，真实外部服务仍属独立条件项。

## 候选与验证记录

修复候选为 `8f647d8bc9c91030c47b0c6b8add08f3d87a8dcc`。真实产品正例和真实写请求负例均使用从本候选逐字节核对的 18 个受保护文件。7 个受保护文件和 1 个隔离产品驱动有变化。 [保护文件差异](protected-diff.json) · [候选 Git blob 摘要](artifacts/current/candidate-source.json)

| 实际执行 | 结果 |
| --- | --- |
| `stage6_infra_smoke.py --real-product` | 完整 CLI 退出 0，`executionMode=infrastructure`，`nextStageAllowed=false`。通过原真实认证、同源转发、两个文档导航、同文档操作、合法共享、同库双 JVM 及新历史和传输验证。 [CLI](artifacts/current/product-live/cli-positive.json) |
| 原 `product_controls_repeat.py` 在修复候选重新执行 | 两个重大反例分别退出 1。REST 拒绝原时点不一致，SSE 拒绝原到达顺序不一致。原数据变异方式及预期不变。脚本内另有正例及原错窗口、DOM、游标、批准与冻结对照，均符合预期。 [对照结果](artifacts/current/original-controls/results.json) |
| 真实故障注入及恢复 | 收到持久事件 112、113 后，按冻结对照实际送达 113、112、113，随即断开。Chrome 实际以 Last-Event-ID 113 重连。随后恢复到该窗口的持久事件 147，DOM 去重、顺序及完整性验证通过。 |
| 历史窗口及负例 | 正例实际记录 16 条业务 API、5 条同源静态请求。历史位置为 1，前后运行快照、队列、收据与调用计数一致。本轮该窗口的模型请求计数保持 36，外部查询计数保持 0。负例实际发送 POST 并收到 405，前后只读快照仍一致，完整 CLI 退出 1 并定位到写请求。删除清册、变更窗口归属也各退出 1。 [实际观测摘要](artifacts/current/runtime-summary.json) · [405 写请求 CLI](artifacts/current/final-write/cli-history-write-rejected.json) |
| 原隔离 CLI 和单次导航反例 | 正例退出 0，26 个原拒绝对照保留。真实单次导航冒充两场景退出 2。全部隔离报告保持 `nextStageAllowed=false`。 [隔离正例](artifacts/current/legacy/cli-positive.json) · [单次导航](artifacts/current/legacy-single/cli-single-navigation.json) |
| 原七个独立反例与可信 v2 | 原 `reproduce.py --case all` 退出 0，在各自固定候选复现缺陷行为。可信 v2 独立重放的完整隔离 CLI、无 runtime 状态及协议对照均退出 0。原阶段1～5入口及其历史文件字节保持不变。 [重放记录](artifacts/current/legacy-replays/replay-execution.json) |
| 后端、前端、构建、格式与架构 | 后端实际 `mvn -B verify` 退出 0，175 项且无失败、错误或跳过，Spotless 覆盖 reactor。前端实际 14 套件、86 项通过，生产构建退出 0。POM、JDK 依赖方向及历史无环断言退出 0。 |
| 门禁全量及范围 | 85 项通过，保留原 81 项和断言，新增 4 组对照。按原可信版本和历史索引核对 154 项检查、358 条关联、65 个变体及 151 项最低覆盖。 [回归记录](regression-results.json) |

在隔离环境用 `stage6_infra_smoke.py --real-product` 重跑真实正例，另用 `--history-write-control` 运行真实写请求负例。两个旧重大反例使用与[原样复现](reproduction.md)相同的 Reviewer 脚本。完整报告、运行产物、索引及原/归档 SHA-256 见 [证据索引](evidence-index.json)。

业务代码、两层冻结验证、V3.1 指南、AGENTS.md、原阶段历史冻结资料、原草案检查项及已批准标准均未修改。阶段6正式开工仍待第二次独立验证及负责人后续决定。样例验收报告仅存在于独立运行目录。
