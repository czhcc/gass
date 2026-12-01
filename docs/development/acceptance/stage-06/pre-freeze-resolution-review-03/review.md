# GASS 第六阶段开工阻塞专项适配第三次独立验证

**独立验证结论为 PASSED。** `S6-PREFREEZE-002` 已关闭，`S6-PREFREEZE-001` 与 `S6-34` 历史只读证据缺口保持关闭。候选 `efa1ae32c09978991cdfe97b0434555fc0e2aee1` 具备登记为新可信门禁版本的条件。由项目负责人确认可信 SHA 和受保护文件摘要后登记。第六阶段正式开工授权按原流程办理。

## 输入与范围核对

- 2026-12-01（Asia/Shanghai）在 Windows 隔离环境执行。修复候选 `efa1ae32c09978991cdfe97b0434555fc0e2aee1`，交付登记提交 `a083406370b557ad75ad441b6d5a18c90862c35c`，第二轮失败候选 `8f647d8bc9c91030c47b0c6b8add08f3d87a8dcc`。当前已登记可信门禁为 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc`。真实产品隔离样例的业务源码来自正式基线 `e5f717dd6725715609748ae30c9f5a715531c103`。开始时工作区只有未跟踪的 `.idea/`。独立导出并核验 18 个受保护文件 Git blob，本轮 4 个变化均属获批专项范围。 [候选与受保护文件](target/input-audit.json) · [定向修复](../pre-freeze-resolution-repair-02/report.md)
- 按原专项方案和批准、本轮补充验证要求、两份 V3.1 指南及 AGENTS.md 执行。首轮 773 份、第二轮 1,173 份原始资产逐份校验，报告和索引摘要一致。重放使用与索引字节一致的两轮 Reviewer 脚本，在各候选新建的真实隔离运行里执行原变异和原预期。前两轮原始目录均保留。 [原批准](../pre-freeze-resolution-approval.json) · [首轮报告](../pre-freeze-resolution-review/review.md) · [第二轮报告](../pre-freeze-resolution-review-02/review.md)

## S6-PREFREEZE-002 原样复现和关闭结论

相同变异作用于真实浏览器采集，重算命令元数据及索引，再实际执行完整 CLI。隔离报告均保持 `nextStageAllowed=false`。

| 原样反例 | 旧候选 | 修复候选 |
| --- | --- | --- |
| 保留断开观测，将实际客户端检查点之后的重连游标 113 改为 112 | 退出 1 | 退出 1，实际重连游标与客户端检查点不符 |
| 只删对应代理断开观测 | 误退出 0 | 退出 1，缺少匹配的断开证明 |
| 同时删除断开观测并把 113 改为 112 | 误退出 0 | 退出 1，缺少匹配的断开证明 |
| 首轮原始反例，交换同一正常连接两条事件的 CDP 到达 ordinal | 原失败行为已在前轮原样复现 | 退出 1，事件到达顺序与观测不符 |

[旧候选原样输出](target/old/browser-controls.json) · [修复候选原样输出](target/browser-controls.json) · [首轮原始反例复验](target/independent-rerun-results.json)

冻结的重连场景直接进入校验。受保护观察器从 Chrome CDP 记录请求、到达顺序和终止事件，从同一工作台原生 EventSource 记录客户端开、闭及检查点。门禁将客户端信号、CDP 终止、转发标识、受管认证、业务 runId、执行窗口、原连接和恢复请求对账。已批准的主动注入还须提供同一连接的代理断开观测。末次继续读取必须覆盖独立快照的持久事件末端，DOM 必须包含已证事件且保持排序、去重。

本轮另用真实输入执行 7 项独立 CLI 对照。缺客户端断开信号、终止落在窗口外、借用另一业务运行、EventSource 实例或 frame 的信号、借用下一连接的终止，以及恢复帧缺失但数据库和 DOM 仍有该事件，全部退出 1，并定位到相应归属或完整性检查。 [独立专项 CLI](target/supplemented-cli-results.json) · [具体输入及摘要](evidence-index.json)

## 实际正链与合法历史重放

| 正向或反向路径 | 实测 |
| --- | --- |
| 正常 SSE 和获准的主动乱序注入 | 原生窗口按实际到达和持久序号递增。隔离代理使用同轮真实事件执行重复、乱序和断开。Chrome 记录原始到达，按实际检查点精确重连，后续持久帧连续，DOM 去重排序。 |
| 已批准的较早游标重放 | 在另一份新建隔离样例中冻结有限回放策略，用独立 Chrome 夹具关闭原生 EventSource 后创建新的 EventSource，实际在确认位置 147 关闭，使用 `after=144` 收到 145～147。两个实例和连接由 Chrome 独立观察，回放事件由真实 GASS JVM 返回，原页面处理器接收，DOM 时间线保持去重和顺序。完整 CLI 退出 0，`nextStageAllowed=false`。仅给新连接补入不符合该策略的 `Last-Event-ID` 时，完整 CLI 退出 1。 |
| 真实产品完整 CLI 和 JVM 恢复 | 标准真实样例退出 0，`executionMode=infrastructure`，`nextStageAllowed=false`，5 项检查、3 条实际命令、23 份证据。真实浏览器使用同源认证、不同导航、同文档操作和明确共享。首个 JVM 的 Action 收据故障触发回滚，第二个 JVM 重开同一 SQLite，重试和幂等重放返回 200，只留下一个有效收据。 |
| 历史窗口只读 | 实际历史位置、独立回放及 DOM 相符。浏览器业务请求逐项对账代理清册，状态和事件位置、队列、收据、模型请求与外部查询计数前后一致。独立隔离写请求真实收到 POST/405，完整 CLI 以历史窗口包含业务写请求退出 1。 |

[标准真实产品 CLI](target/product-live/cli-positive.json) · [完整标准运行摘要](target/independent-runtime-summary.json) · [实际获准重放记录](target/physical-approved-replay.json) · [获准重放 CLI](target/actual-replay-final/cli-positive.json) · [错误重放请求头 CLI](target/actual-replay-final/cli-replay-unexpected-header.json) · [实际历史写负例](target/product-write/cli-history-write-rejected.json)

历史重放的独立驱动只在临时隔离 Git 样例中调整场景策略及测试夹具，受保护工具和业务源码均取自固定版本。第一次独立夹具在文档初始化时未能安装观察钩子，调整该夹具的初始化顺序后执行成功。初始失败日志与最终实测按不同运行保存。 [初次夹具日志](target/actual-replay.log) · [最终夹具日志](target/actual-replay-final.log)

## 累计回归与范围保护

- `S6-PREFREEZE-001` 原错误继续拒绝。另从修复候选构建、独立启动真实 GASS。图谱版本保持 0，模拟时间从 0 推进到 11。REST 前后 SQLite 读取及对应真实持久事件通过。丢失推进事件、错误分支和取点不稳定均拒绝。 `S6-34` 已通过上述真实只读及 POST 反例，保留缺请求清册、跨窗口、跨源和模型计数变化的拒绝。 [真实逻辑时钟](target/clock-live/clock-proof.json) · [历史证据反例](target/browser-controls.json)
- 两层冻结实现、V3.1 指南、原审批、基线、草案、AGENTS.md 和阶段 1～5 历史资料核对一致。第一层独立负责人记录、冻结契约、审查链、第二层摘要和登记时间的正反例通过。冻结清单保留 154 项检查、358 条原验证关联、65 个变体及 151 项最低覆盖。逐项删除 151 个最低覆盖项，均被拒绝。 [输入及覆盖审计](target/input-audit.json) · [两层冻结原样对照](target/independent-rerun-results.json)
- 原七个独立基础设施反例在各固定旧候选重现，可信 v2 独立回归通过。本候选旧隔离 CLI 正例、26 个拒绝对照及单次导航反例均符合预期。本候选独立环回协议和无 runtime 状态复验通过，冒充真实协议、无关联状态及测试证据被拒绝。 [历史反例](target/old-exact.log) · [可信 v2](target/trusted-v2.log) · [协议](target/protocol-observer-controls.json) · [状态对照](target/formal-state-controls.json)
- 旧候选 85 项和新候选 95 项门禁测试分别实跑，按测试名核对保留原 85 项。候选 Maven 后端全量 175 项、Spotless、依赖架构、Vitest 前端 86 项和生产构建均通过。前端使用同一锁文件的本机已安装依赖。最终 JUnit 无失败、错误和跳过。 [原门禁](target/units-before-repair.log) · [新门禁](target/units.log) · [Maven](target/maven-meta.json) · [Vitest](target/vitest.xml) · [架构](target/architecture.log)
- 阶段 1～5 按各自冻结输入复跑 11 份正式记录，当前入口与历史门禁结论一致。23 份原历史独立 Java 夹具覆盖原 53 个必验方法，共运行 19 套 59 个方法。两侧历史浏览器各 9 项通过，并发各观测到 200/409 及一次提交，三个历史运行重开无差异。真实两侧 HTTP 比较各核验 16 个查询观测，差异为 0。 [历史门禁](target/historical-replays.json) · [历史 Java](target/historical-java-results.json) · [历史运行](target/historical-runtime.log)

## 准入

本次专项通过，已批准范围内无开放 BLOCKER 或 MAJOR。候选可由负责人登记为可信门禁版本。正式开工仍须完成基线登记、第一层业务契约批准与冻结、真实服务适用性和预算决定及 6A 开工授权。本轮交付仅新增独立报告与证据。 [证据索引](evidence-index.json)
