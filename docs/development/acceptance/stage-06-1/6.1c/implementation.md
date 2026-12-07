# Stage 6.1C 推演工作台实施检查点

开发分支 `feat/stage-06-1-simulation-workbench`。基础实现提交 `0123f30fdf3ef9098494713bf6a42b7aa23a4e76`，跨 JVM 恢复和比较核对提交 `c4447328537efb02ad7bb5ef27e6842030591322`，最终实现提交 `e1df2a9125bbd75c86450ee56ac1b41a78ba7cb9`。负责人接续授权见 [补充批准](owner-supplement.json)。正式专项基线为 `be4600154e0345b4a0545a147429518c673cb845`，[业务清单](../check-manifest.json) SHA-256 为 `986d61673928e8072f85e8501c7bb35d0330999226a7a39f41fa718bc34c7c97`。

## 实现

- 多轨时间线按实际事件序号排列，列上标出模拟时点。领域、研判、规则、Action、知识及运行评价各自分轨。浏览范围和轨道过滤保留回放位置，排队工作使用服务端调度记录独立展示。
- 点击历史事件读取对应快照和通用证据。状态变更、任务、Action 收据及因果链接沿用持久化记录。实时位置、回放位置和证据快照各自显示时点、版本及序号。SSE 继续按运行及序号隔离，并处理浏览器离线后旧代理连接仍保持打开的情况。
- 知识候选通过现有只读授权接口获取。候选对象和关系使用独立虚线图层，源版本和覆盖范围在审批面板展示。预览接口额外返回实际提供方及候选关系引用的已提交端点标识。提交后的对象、状态、来源及收据来自正常服务端读写接口。
- 右侧对象面板从服务端能力清单展示当前对象或关系可执行的 Action。人工操作使用真实角色、参数、预期图谱版本及幂等键，历史及比较视图保持只读。
- 历史分支引用真实父运行和选定事件切点。方案比较通过 `/api/runs/compare` 获取差异，分别读取左右运行的当前快照、评价与身份，并在查询前后核对时点、版本及事件序号。两个 Cytoscape 实例保持各自数据和视图，共同对象从同一套初始坐标绘制。支持同步画布视野及对象选择。不同外部知识基线、时点、规则或目标配置有明确提示。
- 原 `/#/studio` 与新增 `/#/workbench` 使用同一推演会话。原冻结要求、Stage Gate、业务调度、目标证明、预算及持久化机制沿用既有实现。

## 复核顺序

1. 打开 [本地推演工作台](http://127.0.0.1:5180/#/workbench)。隔离实例使用本机临时登录信息，用户名和密码见 `backend/target/stage61-6c/delivery-preview/access.local.txt`。
2. 选择设备运行，切到「演化推演」。切换轨道和浏览范围，点击确有状态变更的事件，并在「证据」中展开「实际事件与因果」。
3. 在审批与干预截图或对应运行中查看候选预览、审批收据和 Action。交付时设备父运行的候选已经审批，同切点两个子运行已经计算至 T3。复做写操作可用归档夹具新建隔离实例。
4. 打开「方案比较」，左侧选 `Control 6.1C`，右侧选 `Intervention 6.1C`，比较当前状态。定位 C 和 D，查看两侧实际评价。任一侧换为 `Pre-import basis` 可查看外部知识基线提示。
5. 从运行导航打开「推演与回放」，用相同运行 ID 核对。三个 6.1B 运行以 `6.1B paths`、`6.1B nodes`、`6.1B subgraph` 登记。

## 工程与业务验证

- Maven 相同四个模块执行 `spotless:apply verify`，后端 220 项通过，格式及架构检查通过。
- 前端 `pnpm test` 共 111 项通过，`pnpm build` 成功。Vite 保留原比较组件的 500 kB 分块大小提示。
- 历史原样 110 项及历史类型化 36 项通过。后者在实际 Chromium 旧页面补测三个浏览器证明后，统一重跑 36 项。
- 银行原样夹具核对一分钱转账、同币种守恒、重试、重导入和来源保护。设备独立夹具核对纯 ECA 零模型与零外查、合法审批、拒绝、过期、暂停、取消、同库重启及已提交 Action 幂等。

### 真实 Chromium 实测

| 场景 | 实际结果与证据 |
| --- | --- |
| 自然演化、任务和时间线 | 系统 B 在 T1/v2 故障，真实研判请求等待知识审批。待执行的 T2 规则及 T3 观察事件单独列出，轨道过滤保持历史游标。 [1440×900 演化界面](evidence/browser/01-evolution-approval-pending.png) |
| 候选预览与审批 | 候选 D 和候选关联单独展示，图谱实际已有 4 个对象和 2 条关系。批准后 T1/v3 增至 5 个对象和 3 条关系，原调度队列与既有 Action 收据保持一致。 [候选预览](evidence/browser/02-candidate-preview.png) · [审批前后对账](evidence/browser/03-approve-does-not-advance.json) |
| 人工干预与同切点分支 | 在同一父运行 T1/v3、序号 #54 分出两条运行。浏览器从对象面板选取实际授权角色及能力，D 由 STANDBY 变为 ACTIVE，只有一笔 USER_INTERVENTION 激活收据。 [历史分支](evidence/browser/04-history-and-fork.png) · [Action](evidence/browser/05-authorized-action.png) |
| 当前状态比较 | 对照分支 T3/v4 的 C 为 STOPPED，D 为 STANDBY。干预分支 T3/v6 的 C 为 RUNNING，D 为 ACTIVE。E 两侧始终为 UP，父运行仍在 T1/v3。切换到导入前分支显示外部知识基线不同。 [1920×1080 双图](evidence/browser/06-dual-branch-comparison.png) · [比较限制](evidence/browser/07-different-knowledge.png) · [HTTP 与 SQLite 对账](evidence/runs/device-http-sqlite.json) |
| 状态变更与因果 | 实际事件打开对应时点、版本和状态。浏览器读取持久化因果链，并可保持整图上下文、切换到证据子图、恢复全图后保持历史位置。 [事件因果](evidence/browser/14-recorded-causality.json) · [ECA 状态高亮](evidence/browser/16-contextual-eca-highlight.png) · [恢复全图](evidence/browser/17-context-restored-after-subgraph.png) |
| 页面兼容和恢复 | 同一运行打开两个入口，图谱状态及事件历史一致。通过 Chromium 重连、双 JVM 重开同一 SQLite 及收据对账，确认同一页面和历史游标保留，只读回放期间继续接收原运行后续 SSE。恢复轨迹仅有一笔激活并继续至 T3/v6。 [旧页面对账](evidence/browser/11-legacy-run-compatibility.json) · [SSE 原始观测](evidence/browser/15-http-sse-observations.json) · [双 JVM 与收据](evidence/jvm/restart-http-sqlite.json) · [重连截图](evidence/jvm/04-recovered-same-page.png) |
| 6.1B 三种研判 | 真正的 AgentScope 本地模型协议执行路径排名、节点排名与两跳关联子图查询。验证并列、平行边歧义、节点选择、截断提示及历史定位。 [路径排名](evidence/browser/08-path-ranking-regression.png) · [节点排名](evidence/browser/09-node-ranking-regression.png) · [关联子图](evidence/browser/10-related-subgraph-regression.png) |

设备闭环、双图比较、6.1B 回归及 JVM 取证使用 `c4447328537efb02ad7bb5ef27e6842030591322`。最后一处画布变更只调整高亮和子图的相机行为，单独在 `e1df2a9125bbd75c86450ee56ac1b41a78ba7cb9` 重跑前端测试、构建和两张图谱证据。

## 复跑与边界

在仓库根目录以 JDK 21 构建后端，以锁定的前端依赖构建生产包。
设置 `GASS_61C_PREVIEW_RUN=delivery-preview` 后，在本机跑 [preview.py](fixtures/preview.py) 启动 5180 前端及独立 Java、SQLite、确定性本地 LLM 和只读 MCP。以 `-RunDirectory backend/target/stage61-6c/delivery-preview` 及本机 `-Cli` 路径，依次执行 [browser-device.ps1](fixtures/browser-device.ps1)、[browser-followup.ps1](fixtures/browser-followup.ps1) 和 [browser-context.ps1](fixtures/browser-context.ps1)。重启窗口用 [restart-preview.py](fixtures/restart-preview.py) 和 [browser-jvm.ps1](fixtures/browser-jvm.ps1) 独立执行。脚本使用临时登录信息和隔离 Chromium 上下文，原始业务证据与文件摘要见 [索引](evidence/index.json)。

比较接口本次仅证明各自运行的当前状态，跨知识基线、规则或评价时点的差异需保留其适用限制。候选层没有可核验端点时会提示并保留候选详情。检查点完成后由负责人实际操作确认，再组织 Stage 6.1 正式独立验收。当前证据属于开发自测。
