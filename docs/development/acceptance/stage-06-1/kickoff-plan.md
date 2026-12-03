# Stage 6.1 开工审批材料

当前状态为待负责人批准业务验收标准及正式开工。本次提交只包含准备材料。

- [基线登记及实测结果](baseline.json)
- [具名验收清单草案](check-manifest.draft.json)及[草案摘要](check-manifest.draft.sha256)
- [前六阶段逐项累计回归映射](cumulative-regression-map.json)
- [主设计原型](../../../design/workbench/analysis-prototype.html)和[设备原型](../../../design/workbench/simulation-prototype.html)

## 基线与前置准入

开发分支为 `feat/stage-06-1-simulation-workbench`，从 `be4600154e0345b4a0545a147429518c673cb845` 建立。指南引用的产品基线 `172a42dfab4c64e5302bc4fafb7401c0e46632a2` 是其祖先，两者的后端、前端、门禁脚本和验收夹具树一致。工作区原有未跟踪的 IDE 文件和阶段6补验驱动目录按 Git 基线隔离处理。

阶段6正式候选为 `42d4ac9218f1a16a832adc460f6266c5cb8c93b9`。[修订双轨独立验收结果](../stage-06/attempt-01/supplement-01/result.json)记录 151 通过、3 项原批准不适用。项目负责人已[正式准入](../../review/stage-06/closeout/owner-admission.json)。[原自动门禁](../stage-06/attempt-01/original-stage-gate-report.json)保留 BLOCKED、退出码 2 和 `nextStageAllowed=false`。正式准入记录未授权阶段7开工。

## 当前组件与接口的复用

| 区域 | 当前可复用能力 | 本专项的实施边界 |
| --- | --- | --- |
| 导航 | `router.ts` 解析工作区散列路由，`Workspace.vue` 管理菜单、深链、语言和场景启动，`App.vue` 承载应用入口 | 在原“推演与回放”之前新增“推演工作台 / Simulation Workbench”，使用 `/#/workbench?run=<runId>`。保留 `/#/studio`、旧菜单、旧 UI 和场景现有启动行为。工作台只读进入已存在的运行，创建和推进由用户明确触发 |
| 会话、回放和控制 | `RunStudio.vue` 已处理读取、运行控制、SSE 和回放。`usePlayback` 处理事件及播放状态，`api.ts` 和 `types.ts` 提供共享请求及结构。获取运行、状态及事件使用现有 `GET /api/runs/{id}` 下的 `state`、`events?after=`、`stream`、`replay?sequence=`，运行控制使用现有 `step`、`resume`、`pause`、`stop`、`inject` | 先为旧行为补对照，再复用加载、写入和订阅逻辑。分开活跃运行、历史快照、比较状态和请求代次。先核对运行身份，再按 runId 和 sequence 去重、补齐和排序，重连沿用已收游标。切换和卸载释放订阅与计时器并丢弃过期响应。回放控制与计算控制分开 |
| 图谱和检查器 | `Graph.vue` 已使用 Cytoscape 渲染节点、关系、方向及单选高亮，`EntityDetails.vue`、`ObjectProvenance.vue` 支持对象和来源展示。`GET /api/runs/{id}/state?version=` 提供运行快照 | 新工作台支持多节点及多关系高亮、证据子图、键盘可用列表和独立候选覆盖层。新页普通更新保留当前视角，显式适配画布；保留旧页交互。历史读取使用指定运行和快照 |
| 目标、任务及因果 | `RunWorkbench.vue`、`ObjectiveContractView.vue`、`ObjectiveResult.vue`、`HierarchyTrace.vue`、`EventDetails.vue`、`CausalTrace.vue`。沿用 `workbench`、`tasks`、`reasoning-requests`、`agents`、`usage`、`outcome`、`evaluation`、`causality`、`causal-snapshot`。现有结果可按 `evidenceSequences` 跳转 | 将目标范围、覆盖、公开研判结果、事件窗口和后端运行状态分别呈现。以稳定事件身份定位，不从目标文字猜模式，不公开私有思维链 |
| 路径和节点证据 | `WorkerTools` 的 `GRAPH_QUERY_RESULT` 保存 taskId、tool、arguments、effectiveArguments、result、scopeIds、reused。 `RunGraphReadService` 执行授权投影与缓存。 `GraphQueries` 在启用有向边上的节点路径保留 from、终点、类型计数、完整性和并列信息。`ObjectiveProof` 执行服务端完成校验 | 优先复用受权事件与快照。若身份/作用域/历史关系投影无法安全重建，评估窄范围只读证据投影接口。服务端核对运行、事件、任务范围、版本及覆盖修订；不修改查询数学语义、权限或目标证明。平行边按实际授权快照标明歧义，旧证据缺关系身份时降级为已核实节点 |
| 知识、审批与干预 | `KnowledgeWorkbench.vue`、`ObjectActions.vue`；使用现有 `knowledge/settings`、`query`、候选 `preview`、`imports`、`reject`、`grants/revoke` 及 `provenance`，以及 `action-capabilities` 和带 expectedVersion、Idempotency-Key 的 `actions` | 待批候选作为覆盖层单独呈现，保持图谱、指标及模拟时钟。提交后基于服务端结果同步。只读/比较模式不写业务状态，历史分支操作需显式确认 |
| 分支和比较 | `Comparison.vue` 已显示差异与领域评价；`ContinuationController` 提供 `branches`、`fork` 和 `compare?left=&right=`。`HistoryService.compare` 比较两运行当前状态，核对世界模板，并给出知识基线差异提示 | 两个 Cytoscape 实例使用独立的 run/version/time 和快照。明确当前状态、历史观测时点和可比限制。初始共同切点不代表此后的知识基线、规则、评价范围或时间条件相同；不推导因果收益 |

两份 HTML 在本地 Chromium 打开。主原型用紧凑控制栏和状态栏、左侧运行树、中央图谱、右侧研判证据、底部多轨时间线组织路径研判；旧设备原型补充审批覆盖层及分支比较交互。正式 UI 采用真实 API 与状态渲染。原型里的节点、序号、徽标数值和脚本仅用于设计参考。

## 实施顺序和检查点

### 6.1A 工作台框架与运行会话

先编写路由及会话回归，覆盖旧路由、相同运行的导航与刷新、真实空图、错误/断线、过期请求和历史游标保护。建立五区布局、折叠与恢复、独立滚动、响应式与键盘基础；接入真实控制、事件轨及只读回放。按草案核对写请求、运行数量和版本、时钟、模型/Action 计数。实际产品在 1440×900 和 1920×1080、100% 缩放下展示。负责人操作并确认 6.1A 布局后再推进 B/C。

### 6.1B 研判证据与图谱

先实现路径、并列、截断、授权及历史降级的可复算测试，再接入证据视图、对象排名、关系检查器和结论跳转。路径延伸单独核对它引用的实际查询。以冻结参数标明从指定起点得出的局部结论；外部 UNKNOWN、搜索未完成、并列结果截断分别展示。仅在现有受权事件和历史快照无法满足投影时增加窄范围只读接口及权限测试。

### 6.1C 演化、审批与比较

先复用阶段6冻结设备场景，验证 T1 审批、作用域、幂等和共同切点。实现真实时间线、审批覆盖层、显式 Action、独立双图比较和范围限制。保持 T1/v3 分支点、T3 干预恢复与未干预停止、E 不变及纯 ECA 零调用。最终收集路径研判、设备实时审批、历史只读和双图比较的真实 Chromium 首屏及操作。实际跨 JVM 重启使用同一浏览器页面、运行及 SQLite，对账游标和业务收据。

## 累计回归的实际执行方式

历史清单按检查 ID 去重后为 154 项，其中 151 项继续适用。阶段1～5各自的 31、46、60、79、101 项仍可从逐项映射找回原判据，阶段6的 358 条验证关联和 65 个场景变体完整保留。正式验收对当前候选执行原适用的业务与工程断言，同一次实际执行可为多个有独立断言的检查提供证据。原自动门禁结论作为历史记录核对，既有可信工具测试作为历史保护回归单独实跑。

| 必须重点重跑的历史能力 | 验证落点 |
| --- | --- |
| 阶段1 原场景、信息泄露闭环、运行收据、重开及回放 | 原浏览器、HTTP 及 SQLite 夹具，补原旧入口实际浏览器操作 |
| 阶段2 STAGE02-001 银行一分钱转账、同币种守恒及非法条件；STAGE02-002 派生对象、Action 能力、查询缓存与证据隔离 | 原银行和可见性测试，增加新工作台证据可见性对照 |
| 阶段3 STAGE03-001 严格时钟、投递后恢复、幂等、终止及历史分支 | 原故障夹具和实际跨 JVM / SSE 对账 |
| 阶段4 ECA 自主传播、重复事件、禁止非法规则和重启 | 原传播、安全、恢复及收据对账 |
| 阶段5 包边界、历史来源、模拟状态保护和目标证明的查询参数绑定 | 原架构、回放、知识权限及目标证明夹具，包含目标范围、终点与版本负例 |
| 阶段6 REQUEST、权限、预算、同库双 JVM、设备综合及历史只读 | 重跑原方法、110 项历史及 36 项类型化证明和独立迟到 Action；沿用三个外部条件的不适用批准，确定性依赖和本地协议仍实测 |

## 本次提请批准

- 批准草案中的通过标准、独立场景、最低证据、适用性、草案引用的累计回归策略及专项范围。
- 批准采用自动化、独立 Session 真实业务/Chromium 验收、负责人实际视觉及交互确认的专项准入方式。6.1A 的视觉确认作为内部检查点，B/C 最终统一独立验收。
- 后续执行定义按实施完善，正式交接时登记实际命令、夹具、环境和证据路径。变更已批准业务标准须取得重新批准。
- 收到明确授权后登记实际批准和冻结时间、正式检查清单及 SHA-256、Git 冻结提交和仓库外独立批准原件，随后执行 6.1A。本次尚未到该步骤。
