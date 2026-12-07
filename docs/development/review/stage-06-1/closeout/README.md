# Stage 6.1 推演工作台结项

Stage 6.1 第一次正式独立验收最终结论为 **PASSED**。负责人正式准入 **APPROVED**。正式候选为 `e8cc2eda2b0dcd930bee1f616e47a8a34075951f`，开发基线为 `be4600154e0345b4a0545a147429518c673cb845`。冻结清单 SHA-256 为 `986d61673928e8072f85e8501c7bb35d0330999226a7a39f41fa718bc34c7c97`。第七阶段开工仍需单独授权。 [负责人正式准入](owner-admission.json) · [正式验收摘要](final-acceptance-summary.json) · [冻结清单](../../../acceptance/stage-06-1/check-manifest.json)

## 已交付能力

| 批次 | 可操作的成果 |
| --- | --- |
| 6.1A | 新增“推演工作台”及 `/#/workbench?run=<运行ID>` 深链。五区深色布局、共享运行会话、真实 REST/SSE、固定底部时间线和实时与历史状态隔离。原“推演与回放”菜单及 `/#/studio` 继续可用。 |
| 6.1B | 基于真实结构化查询和事件展示路径、路径排名及并列、节点排名、关联子图、状态变化和因果链。同一 Cytoscape 画布支持高亮、证据子图、实际计数贡献及来源。关系不唯一时明确提示歧义。历史证据使用相应快照与授权范围。 |
| 6.1C | 按领域、研判、ECA、Action 和知识事件分轨。提供待审知识独立预览、批准与拒绝、授权人工干预、历史切点分支和当前态双图比较。比较展示真实属性差异、因果、知识基线及可比性限制。 |
| 最终体验优化 | 保留对象类型样式并叠加实际业务状态。改善双图属性与关系摘要、审批与干预面板、长名称与参数、时间线高度、分支信息和深色标题。 |

新旧入口复用运行加载、订阅、回放和控制。工作台复用已授权的 Action、知识审批、历史及比较服务。新增服务端图谱证据投影为只读。审批、干预、分支、逻辑时钟与重复提交仍由服务端约束。 [6.1A](../../../acceptance/stage-06-1/6.1a/implementation.md) · [6.1B](../../../acceptance/stage-06-1/6.1b/implementation.md) · [6.1C](../../../acceptance/stage-06-1/6.1c/implementation.md) · [最终优化](../../../acceptance/stage-06-1/ui-polish/implementation.md)

## 独立验收与归档

首轮为 **BLOCKED**，专项 19 项通过、8 项阻塞。补充执行关闭 7 项技术阻塞，补齐 S6-11、S6-34 历史证据。负责人于 2026-12-07 17:08:43（UTC+08:00）确认研判分析、实时演化及知识审批、历史只读回放和双图比较四态在 1440×900、1920×1080 下的视觉与交互，S61-G03 通过。最终专项 27/27、累计适用 151/151、冻结变体 65/65，358 条验证关联均核对，三个历史条件项按原批准不适用，无开放重大缺陷。 [首轮报告](../../../acceptance/stage-06-1/attempt-01/review.md) · [补充报告](../../../acceptance/stage-06-1/attempt-01/supplement-01/review.md) · [最终报告](../../../acceptance/stage-06-1/attempt-01/supplement-01/final-confirmation/review.md) · [四态签认](../../../acceptance/stage-06-1/attempt-01/supplement-01/final-confirmation/owner-confirmation.json)

首轮 1,324 份、补充 436 份原始文件与追加的两份负责人确认文件已逐项核对原 SHA-256 和归档 SHA-256。仓库保留 23 份独立验收、阻塞关闭、签认及索引原文。报告里指向运行目录、现场驱动和截图的链接可在现有本机受控目录 `gass-acceptance-authority/stage-06-1/closeout/attempt-01` 中按原层级解析。隔离运行数据和任何内部日志不随 Git 发布。负责人准入批准原件位于受控目录 `stage-06-1/owner-admission.json`，仓库副本及摘要可对账。 [逐项归档索引](archive-index.json)

## 边界与后续产品优化

双图比较使用两个运行的当前状态，知识基线、评价时点或条件不同时提示限制。中心性只描述当前图谱中的结构特征。模型和 MCP 的正式技术覆盖使用确定性模型、本地 AgentScope 协议及本地只读 MCP。真实外部 LLM 与业务 MCP 专项联调、自动干预搜索及排名、完整图模式与洗钱检测、通用业务指标和实验评价均在本专项交付范围之外。少量视觉细节由负责人确认可归入后续产品优化。

本专项开工前冻结业务标准，实施中登记实际命令、夹具和证据，正式验收由独立 Session 实测后交负责人确认。分开记录首轮阻塞、补充实测和负责人签认，有利于在同一候选上定位属于技术覆盖还是现场确认的问题。阶段 6 原自动 Stage Gate 历史记录仍为 BLOCKED、退出码 2、`nextStageAllowed=false`。 [集成回归](integration-results.json)
