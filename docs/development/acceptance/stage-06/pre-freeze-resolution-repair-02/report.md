# 第六阶段开工阻塞专项适配第二次定向修复

| 项目 | 记录 |
| --- | --- |
| 本轮待审候选 | `efa1ae32c09978991cdfe97b0434555fc0e2aee1` |
| 第二次独立验证失败候选 | `8f647d8bc9c91030c47b0c6b8add08f3d87a8dcc` |
| 现行可信门禁 | `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc` |
| 正式业务基线 | `e5f717dd6725715609748ae30c9f5a715531c103` |
| 开工状态 | 阻塞。本轮开发自测完成，S6-PREFREEZE-002 等待第三次专项独立验证。 |

## 原始复现与根因

从 Reviewer 已保存的三个输入读取原字节，核对旧门禁执行文件 SHA-256，在原独立隔离仓库直接重跑完整 CLI。门禁按顺序退出 `1、0、0`。恢复原隔离正例的输入后逐份核对字节。 [第二次独立报告](../pre-freeze-resolution-review-02/review.md) · [原样重放](reproduction.md)

失败候选的 `scripts/acceptance/stage6_product.py:169–212` 由 `verify_delivery` 检查原始到达顺序。只有当代理账本中的 `disconnectAfterFault` 为真才设置 `recovery_cursor`。冻结场景只触发注入校验，所以删除账本的断开记录会跳过重连核验。`verify_window` 仍检查每条事件大于请求游标，因此真实续读首帧 `114` 在伪造游标 `112` 下仍然满足该局部条件。该路径由 `stage6_gate` 的浏览器证据校验调用 `verify_browser → verify_window → verify_delivery`，之后才匹配冻结断言。

## 修复

- 受保护的 Chrome 观察器以 CDP 请求、响应和结束记录确认每条连接的实际边界，保留事件原始到达次序。同一受管主 frame 中的原生 EventSource 另外在可信事件分发时记录客户端 transport 检查点，并在断开时报告实际值。采集仅保存受控流地址、事件序号和观察身份。 [观察器](../../../../../scripts/acceptance/stage6_browser_observe.mjs)
- 冻结的注入重连场景直接触发 `verify_reconnect`。门禁核对同一窗口、运行、受控转发身份和认证范围，要求原连接真实结束且与客户端信号、下一请求按时序对应。代理注入路径的关闭标记与 CDP 终止必须同时存在。准确续读核对原生客户端检查点与代理实测的新请求头。未收到终止、归属错误、游标错配均拒绝。 [类型化校验](../../../../../scripts/acceptance/stage6_product.py)
- 服务端在代理观测到的发送序列、CDP 收帧序列和客户端原生分发检查点分别记录。门禁允许实际确认位置落后于已收到事件，重连后逐连接核对持久事件，并用独立稳定的结束快照验证末端完整性。对批准的有限历史重放，按冻结回退范围核对实际新 EventSource 的查询游标，再以 DOM 时间线核验去重和顺序。浏览器传输检查点与应用最终处理结果分别由原生分发和 DOM 证明。
- 补充的 `reconnect` 策略只适用于现有真实产品 profile 下的独立场景。第一层已批准的场景策略仍由原冻结比较保护。普通连接的顺序校验、已批准异常的来源检查与 DOM 恢复断言继续执行。证据契约保持 v2。

## 实际结果

真实 GASS 产品通过完整隔离 CLI，退出 `0`，`executionMode=infrastructure`，`nextStageAllowed=false`。该次 CLI 同时核验真实 Chrome 及断开重连、两次独立文档导航、同文档操作、合法共享、历史只读，以及两个真实 JVM 对同一隔离 SQLite 数据库的故障恢复。观察到代理发送 `113、112、113`，Chrome 按该顺序收到，客户端在断开时确认 `113`。Chrome 下一连接请求使用 `Last-Event-ID: 113`，收到数据库中连续的后续事件，DOM 成功去重。 [实测证据](artifacts/product-reconnect.json) · [正反向 CLI](artifacts/cli/product)

在同一份真实、完整的隔离样例上，保留既有输入格式并分别执行 T04、T05、T06。三项均实际退出 `1`。T04 和 T06 因冻结场景缺少匹配的断开证明被拒绝，T05 因实际请求游标与原生客户端检查点不同被拒绝。额外移除 Chrome 终止事件、移除恢复帧、借用其他连接的终止和交换同连接到达序号，也由完整 CLI 拒绝。 [专项矩阵](test-matrix.md) · [补充 CLI](artifacts/cli/supplemental)

原 85 项门禁及架构回归测试保留，新增 10 项，合计 95 项通过。后端 Maven 全量 175 项、Spotless、前端 86 项、生产构建、架构检查通过。原七个反例在对应固定旧候选重现，可信 v2 独立对照通过。隔离旧样例保持 26 个拒绝对照，真实单导航冒充两场景退出 `2`。实际历史窗口 POST 返回 405，完整 CLI 仍以业务写请求为由退出 `1`。历史阶段 1～5 的 11 份报告重新计算得出原结论。154 项检查、358 条原关联、65 个场景变体与 151 项生产最低覆盖保持原值。 [实际命令与产物](regression-results.json) · [历史写请求对照](artifacts/cli/product-write/cli-history-write-rejected.json) · [归档索引](evidence-index.json)

生产代码、V3.1 指南、两层冻结实现、原冻结与审批、正式业务基线和现行可信登记均保留。早于确认点的显式重放由类型化专项对照验证，本轮真实 Chrome 样例执行了同一 EventSource 的原生精确续读与批准的重复乱序注入。两类真实外部服务及预算仍待负责人分别决定，未启用出站调用。 [保护文件摘要](protected-diff.json)
