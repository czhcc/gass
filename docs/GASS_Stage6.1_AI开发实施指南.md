# GASS Stage 6.1 AI 开发实施指南
**版本：V1.0（2026-12-03）｜状态：方案发布，待负责人批准开工**

本专项是第六阶段结项后的产品交互增强，不撤销阶段6准入，不提前实施阶段7。目标不是重排几个卡片，而是增加一个以图谱为核心、支持研判分析和演化推演的专业工作空间，并保留原“推演与回放”。

## 1. 输入、基线与开工
- 产品参考基线：`172a42dfab4c64e5302bc4fafb7401c0e46632a2`；阶段6正式通过候选 `42d4ac9218f1a16a832adc460f6266c5cb8c93b9`。见[结项报告](development/review/stage-06/closeout/README.md)。阶段6修订机制 PASSED、负责人 APPROVED；原自动门禁 BLOCKED/2/false 是真实历史，不是本专项阻塞。
- 开工时先同步 main，核对上述产品基线为祖先、产品和测试是否有意外变化；记录**实际** main 完整 SHA、工作树、两份本专项指南及设计文件和原型 SHA-256。文档发布后的 main 才是正常开发基线，不冒用历史 SHA；若产品已有未经确认变更，先报告。创建 `feat/stage-06-1-simulation-workbench`，不得直接在 main 写代码。
- 阅读 [AGENTS.md](../AGENTS.md)、[专项设计](design/workbench/DESIGN.md)、[独立验收指南](GASS_Stage6.1_AI独立验收指南.md)、根 DESIGN.md、现有 API 和架构说明。下载/在本地浏览器打开两个原型，优先新版 [analysis-prototype.html](design/workbench/analysis-prototype.html)（含设备及路径场景）；[simulation-prototype.html](design/workbench/simulation-prototype.html) 是原始设备方案。
- 在 `docs/development/acceptance/stage-06-1/` 一次性登记 baseline.json、check-manifest.draft.json、实施计划（可合并为简短 Markdown）。按独立验收指南具名检查生成业务清单，含场景输入、独立预期、最低证据、适用性、回归和明确排除项；执行后端、前端、构建基线测试并记录真实结果（可用锁定离线缓存）。负责人批准后冻结 check-manifest.json 与 SHA-256，记录实际批准/冻结时间及仓外独立批准原件，明确授权开工。本文发布不是开工批准。
- 采用专项简化治理（见 AGENTS.md）：开发与正式验收分离、冻结业务标准、候选锁定、独立实测、负责人实际视觉确认和最终准入；不开发新的门禁、不逐物理路径审批、不要求原 Stage Gate 给出通过。执行命令、选择器、夹具和证据路径随开发完善，验收交接前登记；变更业务预期必须重新批准并保留原字节。不得借修订降低验收标准。

## 2. 固定范围及非目标
- 现有菜单“推演与回放”及 `/#/studio` 完整保留；在其前新增“推演工作台 / Simulation Workbench”，路由 `/#/workbench`，支持 `?run=<runId>`。共用同一运行模型及 REST/SSE，切换页面不得创建、重置或推进运行。保留世界、Action、规则、模型、场景、演示菜单。
- 两种业务模式、三种视图：研判分析（对象/路径/子图）、演化推演（单运行）、方案比较（演化的对照视图）。视图是展示选择，不新增运行类型、不改调度语义、不按目标文本猜测业务模式。所有运行可进入适用视图；无证据、无可比运行时明确空态，不能伪造。
- 五区布局、深色分析工作区、中英双语、键盘可达、正常桌面尺寸实际操作；详见专项设计。旧页保持原设计和功能。原型 SVG/内存数据仅用于设计，不复制模拟状态机、硬编码节点、预制结论、事件或审批到正式应用。
- 保留 Vue 3、TypeScript、Pinia、Cytoscape、ECharts、现有 CSS/Tailwind 及 Spring Boot 4/JDK21/AgentScope/CEL/SQLite。优先复用组件和真实接口，不新增 UI 框架、图数据库、运行内核、持久化调度或新的业务引擎。
- 不做完整反洗钱模式检测、通用图模式语言、真实 LLM/MCP 联调、阶段7通用指标/实验、阶段8计划器、阶段9模拟智能体。允许显示现有银行风险/账户/交易证据，但不得把风险候选描述为洗钱事实。未批准外部服务不调用。

## 3. 当前实现及可复用边界
| 范围 | 现有入口（均以实际源码为准） |
|---|---|
| 导航 | frontend/src/router.ts、components/Workspace.vue、App.vue |
| 会话和回放 | RunStudio.vue（现有加载/控制/SSE/回放逻辑）、现有 store、API/types |
| 图谱 | Graph.vue（Cytoscape，目前以单 highlightId 为主）、EntityDetails.vue、ObjectProvenance.vue |
| 目标/任务 | RunWorkbench.vue、ObjectiveContractView.vue、ObjectiveResult.vue（已有 evidenceSequences 跳转）、HierarchyTrace.vue |
| 操作/证据 | KnowledgeWorkbench.vue、ObjectActions.vue、EventDetails.vue、CausalTrace.vue、Comparison.vue |
| 服务端 | backend/app/src/main/java/com/trs/simulation/{api,graph,evidence,history,runtime,agent} |
| 查询工具 | WorkerTools.graph_query、RunGraphReadService、GraphQueries、ObjectiveProof |
现有 graph_path 以指定 from 查询最短路径或指定对象类型计数最优简单路径；路径返回节点序列，排名返回 pathRanking.paths/maxCount/tieCount/tiesTruncated/complete/depthLimited/searchBudgetExhausted 等。graph_metrics 返回 degree/betweenness/bridgeCandidates（推断而非业务风险事实）；graph_get_entity、graph_neighbors、graph_subgraph 返回受权数据及分页/截断。GRAPH_QUERY_RESULT 记录 taskId、tool、arguments、effectiveArguments、result、scopeIds、reused；result 有 version。ObjectiveProof 是权威完成验证，UI 不重写它。现有比较返回实体/关系差异和领域评价、知识基线比较提示，不保证所有实验条件一致。

接口复用（完整方法、参数和响应以现有控制器为准）：
- GET /api/runs、/api/runs/{id}、/state（可选 version）、/workbench、/tasks、/reasoning-requests、/events?after=、/stream（Last-Event-ID/after）、/agents、/usage、/outcome、/evaluation、/action-capabilities。
- GET /api/runs/{id}/replay?sequence=、/causality?sequence=、/causal-snapshot?origin=&sequence=；GET /api/branches；POST /api/runs/{id}/fork（sequence、label、Idempotency-Key）；GET /api/runs/compare?left=&right=。
- POST /api/runs/{id}/step（Idempotency-Key）、/resume、/pause、/stop、/inject、/actions（expectedVersion、Idempotency-Key）；知识 /api/runs/{id}/knowledge/{settings,query,candidates/{id}/preview,imports,candidates/{id}/reject,grants/revoke,provenance}。
- 不新增绕过鉴权的查询入口；不能用世界模板 /worlds/{id}/graph 代替运行/历史图谱。

## 4. 实施顺序
三个实施检查点不是独立正式阶段。先测试后实现，每批提交并展示真实运行效果。6.1A 完成时负责人实际查看布局并批准继续（不另建门禁）；6.1B/C 连续实施，最后统一独立验收。

### 4.1 6.1A：工作台基础与共享会话
1. 增加独立路由和菜单、组件目录（建议 components/simulation-workbench）。导航高亮、深链、刷新、返回旧页。工作台进入时只读加载指定运行；不隐式发送 initial-input、创建场景、调用模型或单步。无运行展示选择/创建入口及空态。
2. 提取/复用 RunStudio 的运行读写和回放逻辑，建议 composables/useSimulationSession.ts 或复用现有 store；不得复制两套状态机。显式区分 route/run、selected snapshot、live/replay/compare、连接及请求代次。路由卸载/切换 run 时取消旧订阅/计时器/过期请求；忽略旧响应，按 runId+sequence 去重排序补齐，重连按已接收游标。两个视图不共享错误的历史游标或选中节点，不重复发写请求。
3. 落实五区结构：顶部运行工具栏与紧凑状态栏、左侧场景/运行/分支、中央 Cytoscape 主画布、右侧任务/对象/审批/证据/结果标签、底部固定多轨时间线（A 先落实真实事件及回放）。目标结论默认摘要，详细原文可展开。主画布必须在首屏，左右/底部可收起并恢复；画布 resize 时正确适配、不因普通状态更新丢失用户视角。详见 DESIGN。
4. 实时/历史只读模式明确；后端状态控制按钮，不能将任务完成等同运行终止或静止。回放读历史快照，返回实时获取实际状态；T0/v0 空图正常打开且不触发业务。保留失败、加载、空数据、UNKNOWN、CONFLICT 和连接状态，不编造数值。相同事件跨时点正确定位；原始审计只按需展开。
5. 运行已通过的原页组件测试；新增新页路由、会话、切换隔离、回放、空图、响应式与键盘测试。真实 Chromium 提交完整首屏（1440×900 和 1920×1080）、折叠及运行控制截图/交互证据。负责人确认布局后再继续 B/C，若反馈仅改变设计细节而不改变冻结业务标准，登记实现决策即可。

### 4.2 6.1B：研判证据可视化
1. 研判分析视图突出目标、范围/覆盖、文字结论与证据、排名及实际查询参数；支持节点排名、最短路径、类型计数最优/并列路径、关联子图。图谱模式：全图、证据高亮（默认定位）、证据子图、状态变化（C）。图例区分计数节点、普通途经节点、候选/推断与实际事实；不增加未证明的边。未获得完整/授权证据时明确限制或拒绝定位。
2. 从实际结论引用的证据事件（如 GRAPH_QUERY_RESULT）读取结构化结果，不解析 LLM 自然语言来推断 ID、路径、风险或完整性。读取对应 runId、sequence、stateVersion、simulationTime、覆盖修订；历史与祖先引用必须经现有受权 API 读取，不泄露父运行未来/未授权信息。引用多个不同版本的证据分别展示，禁止拼成不存在的同一快照。
3. 增强可视化投影协议（建议 GraphEvidenceView，见 DESIGN）。优先复用现有安全事件/快照；如果确有缺口，允许窄范围只读后端端点，例如 GET /api/runs/{id}/graph-evidence?sequence=，具体命名根据现有架构。服务端负责身份/权限、证据来源/版本、路径/计数/截断校验；新增字段向后兼容。不要引入另一套证据存储或改变 ObjectiveProof。历史缺失的关系 ID 明确标注无法精确定位，不补造。
4. GraphQueries 当前将启用有向边投影为 DefaultDirectedGraph，最短及排名只返回节点序列，多重边不能凭相邻节点认定唯一证据边。最小实现：为每一步在**实际查询使用的授权快照**中确定符合算法条件的关系集合；只有唯一边或真实算法记录的边才能称精确关系。若多条合法边，明确“存在多条可行关系，原查询未区分”，显示候选而非任选其一；无法核实时仅高亮节点或标记缺失。若新增精确边记录，必须保留原查询数学语义、并列数、预算/完整性及历史证据兼容，不把节点路径计数悄悄改为边路径计数。不要改变实际 effectiveArguments 或将排名查询空 entities/relations 当空世界。
5. 对“找出涉及最多人的路径”建立独立受控文件 F/人员 A/C/机构 D 及干扰节点、禁用边、并列路径、平行关系、同名节点等夹具；查询范围必须真实匹配冻结目标。当前算法要求 from，未验证所有起点时不得宣称授权全图全局最优。图谱展示实际可证路径及计数；延伸到 D 只能来自证据或单独明确的关联查询，不能在 UI 自行增加已证明路径。完整性、并列截断、外部覆盖 UNKNOWN 均显式展示。拒绝越权/过期/不匹配证据；历史证据定位不重新运行查询或模型。
6. 点击结论/证据 → 真实图谱定位；点击节点/关系 → 检查器及关联证据；切换多个证据保留正确选择；可清除高亮。键盘替代列表、缩放/适应画布及源 ID 原文查看。新增 Java（若后端改动）、Vitest 及 Chromium 实测。

### 4.3 6.1C：演化、审批、干预、比较
1. 时间线按实际 simulationTime 和 sequence 分组，领域事件/任务/规则及 Action/知识等轨道可过滤。用真实事件坐标，时间间隔与顺序可解释；未执行工作单独标记，不能绘制为实际历史。过滤不改变游标。点击事件/任务/因果证据联动快照和图谱；回放控件与计算控件分离。
2. 审批：复用知识组件/后端预览，右侧显示真实候选、来源、冲突、授权、状态及后端确认操作；未导入候选用独立 overlay/图例，不能进入实际图谱或实际计数；拒绝/过期/重复批准/撤权按真实结果更新，不自动推进时钟，不覆盖模拟字段。保留错误反馈。历史/比较模式不执行写操作；历史切点 fork 是明确的新运行操作，非原运行写操作。
3. Action：使用服务端 action-capabilities、实际对象/角色/参数、expectedVersion 和幂等键；不能直接修改 Cytoscape 状态冒充提交。由后端确认后刷新真实快照；失败显示真实裁定，禁止重复 Action、迟到提案和未授权操作。
4. 比较视图从同一父运行切点建立干预/未干预分支，分别加载各自真实状态及身份、版本、时间和实际差异；并列双 Cytoscape 图（共同节点尽量稳定布局，可同步缩放/选择），变化高亮、现有评价及来源、可比较限制。不要把两个图同一个 store/cursor 当作两份结果。当前 compare 只比较当前状态，若无法可靠支持同步历史点，明确标注“当前状态对比”，不伪装历史对比；时间线定位各自快照可独立读取并标明时点。知识基线/时点/规则/目标范围等无法核对时显示限制，不宣称因果收益或现实预测。第七阶段通用指标/实验不提前实现。
5. 真实设备场景按阶段6冻结夹具的业务语义验证：共同 T1/v3 切点，干预与未干预在 T3 分别恢复/保持流程 C 停止，E 不变；审批不推进 T1；唯一导入/激活/收据、纯 ECA 零模型及外部查询。若输入使用不同实际场景，先获批独立预期，不硬编码版本/状态以通过视觉验收。保留银行一分钱、权限、历史只读及恢复回归。交付真实 UI 四状态截图和可复现交互记录。

## 5. 工程实施及正式交接
- 新组件建议 Toolbar、StatusBar、ScenarioPanel、GraphCanvas、AnalysisPanel、Timeline、BranchCompareView；可根据现有代码调整，不以文件名作为验收标准。保留原 API、旧路由及旧测试断言；后端仅新增证据可视化所需窄接口/字段，不改核心调度、Action、证明、权限、数据库；任何确需扩大范围的修改先批准。
- 以实际独立测试证明安全边界。禁止硬编码样例、把原型脚本嵌入生产、篡改数据、模拟生产网络响应、从文字猜证据、公开私有思维链/凭证或隐蔽绕权。原型只在 docs 内。
- 运行 Maven 全量测试、Spotless、架构检查、pnpm 锁定依赖安装、test/build；阶段6常规217+获批独立夹具1、前端97、历史110/36、可信工具111 为参考基线，不以测试数机械通过；核对方法/断言与实际覆盖。受影响的前六阶段业务场景与历史夹具执行累计回归，保留全部阶段6适用业务要求和3个原 N/A；冻结清单明确复用的原检查、执行方式及覆盖映射，不能将 UI 改动当作免除后端回归。阶段6历史门禁只作原样记录/适用回归，不改协议。
- 开发报告、实际命令/夹具版本、场景和证据索引、设计差异、负责人视觉反馈写入 stage-06-1。候选封存前确认工作树干净，完整提交 SHA；执行计划在交接时固定，引用冻结标准及批准。不因普通执行定义变更申请新门禁版本；不允许改预期。
- 独立验收 AI 在指定候选隔离检出执行冻结检查，报告逐项结果；开发 AI 不得自验收。负责人最终实际操作/视觉确认并批准后方可按 AGENTS 合并 main、回归及推送（推送需用户指示）。阶段7另行授权。
