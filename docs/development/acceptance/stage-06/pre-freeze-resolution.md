# 第六阶段开工阻塞专项处理方案

**待负责人批准。** 当前仍为 `BLOCKED_NOT_READY_TO_FREEZE`。业务契约冻结、真实产品采集适配和开工授权均待后续实施。保持 154 项检查、358 条原验证关联、65 个场景变体、151 项生产最低覆盖及既有证据要求。

## 1. 已确认的阻塞

- **流程。** 当前要求开发前冻结完整执行定义。Stage Gate 会逐项比对获批草案与正式清单，并验证具体命令、夹具摘要、套件、输出和类型化证据规则。6A 的持久研判、6B 的工作台和 6C 的综合用例尚无最终接口或测试文件，提前填入路径和摘要会失真。 [AGENTS.md §§2–4](../../../../AGENTS.md#2-验收清单编制与批准) · [清单核验](../../../../scripts/acceptance/stage_gate.py#L201) · [定义核验](../../../../scripts/acceptance/stage6_gate.py#L140)
- **实际观测。** 基线产品实测匿名状态读取为 401，真实登录后 REST 和 SSE 为 200，收到 `simulation` 事件；`#/studio` 的 hash 切换未产生新 loader。状态 JSON 和 SSE 共有 `runId`、`simulationTime`，仍需用事件序号、状态版本和各自的业务字段对账。v2 当前在独立监听器上匹配固定路径、采集匿名快照、要求不同场景有新导航，并要求 REST、SSE、DOM 与状态的同名字段逐值相等。 [实际预检](pre-freeze/observations/product-observation.json) · [浏览器和快照核验](../../../../scripts/acceptance/stage6_gate.py#L587) · [字段对账](../../../../scripts/acceptance/stage6_evidence.py#L89)
- **核查版本。** 正式基线 `e5f717dd6725715609748ae30c9f5a715531c103`、可信 v2 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc`、当前草案 SHA-256 `bd2b5d30b93aa05a7c0ad4c449ceb8d891a5faee8b4775058921a56c52bb1f92`。本次用可信导出的工具重跑下列命令，退出 0，输出 SHA-256 `a011c78232889277cc2a119c350e28f598e007719d2f05f2b03ccb5694b010ed`，与此前独立输出逐字节一致。退出码表示预检脚本执行成功，报告仍为阻塞。 [逐项输出](pre-freeze/precheck-results.json)

```powershell
python -B docs/development/acceptance/stage-06/pre-freeze/precheck.py `
  --tools backend/target/stage06-pre-freeze/tools `
  --evidence backend/target/stage06-pre-freeze `
  --output backend/target/stage06-pre-freeze/resolution-precheck.json
```

## 2. 两层冻结及最小规则调整

| 时点 | 内容及责任 |
| --- | --- |
| **第一层，6A 开工前** | 负责人以实际批准时间、带时区冻结时间及固定 Git 提交批准业务验收契约。契约固定基线、指南和可信基础设施版本、阶段范围、所有检查及原顺序关联、断言 ID、场景输入与独立预期、适用性、最低证据、历史语料及既有验证规格、各项预算、独立 Reviewer 职责和自动准入方式。对待落实项逐项记录命令所属 verification ID、断言/场景和可接受的证据来源及逻辑观测；能在当前基线上核实的绑定同时固定。 |
| **随实现落实，6A → 6B → 6C** | 在第一层规定的来源和语义内登记物理路径、套件方法、安装方式、DOM 选择器、按实际 runId 解析的路由、状态字段投影、报告路径及命令参数。每批附改动 diff、对应断言、夹具 SHA-256、预检结果和独立 Reviewer 记录。输入与预期先于候选实测。若变动触及原期望、作用域、证据强度、必验关系、条件或预算，停止该项并走负责人重批与版本追踪。 |
| **第二层，正式候选形成及登记前** | Reviewer 核对第一层逐项追踪及完整的执行定义，负责人批准最终完整草案及其实际摘要。沿用 `check-manifest.draft.json` → `check-manifest.json` / `check-manifest.sha256`。所有适用命令按当前等强规则结构通过。正式候选使用冻结后形成的最终提交并登记 `candidate.json`，引用最终清单摘要；验收随后在隔离环境启动。开发检查点使用各自原始 SHA，保留真实时间。 |

**清单最小变化。** 新增阶段 6 专用业务契约文件（拟 `business-contract.json`，含版本和批准引用）及追加式执行绑定审查记录。独立 Reviewer 从负责人批准记录取第一层的 Git 提交和摘要，经受控验收环境传给阶段 6 校验。第二层最终草案与清单在共同受核验的 `execution` 内引用第一层提交、路径、摘要及绑定审查索引。原有 `checks` 与关联语义保留；对混合字段显式定义允许补充的绑定字段。冻结契约到最终清单比较范围、检查、适用条件、预算、预期、场景和最低证据，并检查冻结批准、阶段实施记录、最终审批和登记的先后。Git 时间是交叉证据，负责人实际批准记录是时间和授权来源。

**门禁结论。** 完整清单一旦批准，现有通用 `verify_manifest`、草案全等比对及 `resolve_candidate` 可原样用于第二层。现有代码不会核验独立的第一层，也不能接收未完成绑定作为正式输入。建议复用本次产品适配本就要修改的 `stage6_gate.validate_frozen`，仅在正式阶段 6 校验第一层引用、保护投影及独立审查记录，缺失或变化即拒绝；阶段 1–5 和隔离基础设施样例保持原路径。单靠外部预检可提供人工复核，直接调用原 CLI 时仍缺这项保护。候选需要满足当前 CLI 的 `approvedAt ≤ frozenAt ≤ 候选提交时间 ≤ registeredAt`，可在第二层冻结后由携带最终清单的集成提交形成。已有实现提交保留原时间，最终候选仍实跑，杜绝倒填时间或使用此前的报告作为正式证据。第一层契约、审查及可能纳入候选的附件应随候选固化，避免验收时出现未审阅文件。 [候选登记及时间校验](../../../../scripts/acceptance/stage_gate.py#L186) · [工作区检查](../../../../scripts/acceptance/stage_gate.py#L152) · [阶段 6 冻结入口](../../../../scripts/acceptance/stage6_gate.py#L278)

**拟调整规则。** 根 `AGENTS.md` §§2–5，将开工授权、执行绑定批准和正式验收入口分别写清；开发指南 §2.1.1、§11.0、§17 阶段 6 开工指令同步明确开工点；独立验收指南 §2.1、§9.0、§15.1–15.2、§16 输入指令同步明确双摘要、审查时点、候选及失败判定。两份指南按批准版本重新登记实际摘要，V3.0 原字节和阶段 1–5 冻结版本保留。 [开发指南](../../../GASS_AI开发实施指南.md#110-开工准备与门禁适配) · [独立验收指南](../../../GASS_AI独立验收指南.md#90-开工前验收基础设施冻结和证据)

## 3. 真实产品最小适配

| 适配点 | 方案及源码位置 |
| --- | --- |
| 认证和拓扑 | 优先复用双监听器。由可信采集器启动环回前端服务，提供真实生产构建，并把产品同源 `/api` 受控转发到同轮唯一的 JVM 监听端口。验证前端构建摘要和监听 PID，记录浏览器路径到真实后端的方法、状态及时序关联，SSE 保持透传和断开语义。通过真实 `/api/auth/login` 登录，`/api/auth/me` 确认隔离身份。只读观察器使用独立内存会话，仅允许读场景规定的真实资源；测试驱动另行执行场景需要的动作。会话或重启后重新登录，拒绝越界和跨源重定向。归档使用白名单字段，过滤认证头、Set-Cookie、登录载荷和 CDP 中的秘密；凭证经运行时安全引用注入，临时浏览器 profile 不归档。 [认证入口](../../../../backend/app/src/main/java/com/trs/app/AuthController.java#L31) · [鉴权拦截](../../../../backend/app/src/main/java/com/trs/simulation/api/ApiConfiguration.java#L30) · [运行采集](../../../../scripts/acceptance/capture_stage6.py#L244) · [HTTP 观察器](../../../../scripts/acceptance/stage6_observe.py#L19) |
| 路由和执行边界 | 限定现有产品路由模板，绑定实际创建/选择所观测的 runId、服务端事件游标与状态版本，分别记采集身份和产品运行身份。独立 CDP 记录主 frame、完整导航 loader、hash 及同文档操作前后窗口，校验新请求及其归属。要求新导航的 distinct 场景保留不同 loader；同文档场景用新的实际操作及其请求或事件序号形成互斥窗口，要求重订阅时必须有新 SSE 请求。reuse 仍只指向已有的充分观测，旧请求与旧 SSE 帧须按边界排除。 [Hash 路由](../../../../frontend/src/router.ts#L1) · [工作台请求与 SSE](../../../../frontend/src/components/RunStudio.vue#L250) · [CDP 采集](../../../../scripts/acceptance/stage6_browser_observe.mjs#L16) · [窗口规则](../../../../scripts/acceptance/stage6_evidence.py#L194) |
| 类型化对账 | REST 校验身份、状态版本和范围；SSE 校验请求、游标、事件 ID/序号、类型、载荷及重连顺序，必要时以真实事件/回放接口核对；DOM 校验实际文本、选择项、焦点及场景要求的交互结果。以共同身份和实际事件/状态关系关联各源，保留每源独立断言。设备综合另采真实前后状态及事件、业务收据或查询观测；历史只读观测保留动作期间的网络方法和前后状态，证明没有业务写入。限定已有 v2 profiles，拒绝生成自认证的投影或自声明 PASS。 [状态及事件接口](../../../../backend/app/src/main/java/com/trs/simulation/api/SimulationController.java#L293) · [回放与流](../../../../backend/app/src/main/java/com/trs/simulation/api/ContinuationController.java#L144) · [内容核验](../../../../scripts/acceptance/stage6_gate.py#L515) |
| JVM 恢复 | 主路径保留两次真实 JVM、两个 PID、进程生命周期和同一隔离库身份。替换固定空 POST，按已批准驱动先准备实际运行并认证采样，再从真实业务操作触发单个故障，采集故障位置、失败及回滚。重启后重新认证，核对恢复、队列、收据和无重复效果。其余逐故障点经 `STAGE6-REGRESSION-PROOF` 分别记录执行 ID、双 JVM、数据库、独立 JUnit 方法和实际测量，包括无故障对照。报告与测量都须与其进程和命令对账。 [受管双周期](../../../../scripts/acceptance/capture_stage6.py#L276) · [同库校验](../../../../scripts/acceptance/stage6_gate.py#L417) · [恢复及回归内容](../../../../scripts/acceptance/stage6_evidence.py#L116) |

**基线最小正例。** 适配获批后，从正式基线构建真实 JAR 和前端产物，在隔离库通过正常登录和现有接口创建合成运行。用 Chrome 实测两个独立窗口和一个明确共享检查，观察真实 REST、SSE 和 DOM，并以匿名 401、错误 runId/游标、一次导航冒充两个场景作反例。恢复用基线真实 Action 持久化收据，双 JVM 重启后以同库、真实读回和幂等重试核对。若验证采集器的故障回滚合约，可在隔离合成 SQLite 复用基线测试的 Action 收据写入失败机制，经正常 Action 路径采集数据库错误及回滚后再恢复。该用例证明基线支持的观测和回滚，6A 新故障点仍在业务实现后分别实测。保护运行可复用现有隔离模式测试其机制，真实产品预检单独执行，保持现有正式门禁入口。 [基线收据回滚测试](../../../../backend/bootstart/src/test/java/com/trs/studio/SimulationIntegrationTest.java#L202) · [已有基线 Chrome 驱动](pre-freeze/fixtures/browser/product-probe.mjs)

**拟修改文件。** `scripts/acceptance/capture_stage6.py`、`stage6_observe.py`、`stage6_browser_observe.mjs` 负责上述采集；`stage6_gate.py`、`stage6_evidence.py`、`stage6_verifications.json` 负责受保护契约及对账；沿用 `test_stage6_gate.py`、`test_stage6_capture.py`、`test_stage6_evidence.py`、`test_stage6_redesign.py` 追加反例。可将受控转发收敛在现有观察模块并复用现有启动方式。保留通用 `stage_gate.py` 的正式入口和历史校验。优先使用显式登记的 v2 产品观测配置，现有基础设施样例继续校验原结构；正式产品入口要求已批准的观测配置，缺失、未知或降级须拒绝。若实际更改破坏 v2 兼容，须另行批准证据版本及重放对照。任何受保护文件更新均须经独立验证并登记新可信提交及全套 Git blob 摘要。当前 `verify_infrastructure` 要求受信版本是基线祖先且基线、候选和执行工具摘要一致，因此需单独验收适配、更新正式基线登记和双摘要后再冻结第一层。旧基线、批准和历史数据按原版本保留。 [保护校验](../../../../scripts/acceptance/stage6_gate.py#L44)

## 4. 逐项执行阻塞分类

当前 47 个 verification ID 含 `STAGE-GATE` 入口。其余 46 个定义中 10 个结构未通过，36 个通过结构预检。结构通过仍需以下实际执行或固定准备。 [逐项预检](pre-freeze/precheck-results.json) · [历史夹具及来源](pre-freeze/fixture-index.json)

| 结构未通过的命令 | 开工前须完成 | 随实现固定的绑定 |
| --- | --- | --- |
| `STAGE6-ARCHITECTURE` | 独立架构驱动、报告格式和摘要，以实际模块图、POM、迁移及规则下限验证基线 | 6A 起复核运行真实候选产物，阶段 6 最终重复 |
| `STAGE6-AUTHORITY` | 固定身份、范围、版本/租约、过期与并发输入和拒绝后零变化预期，准备 JUnit 驱动 | 6A 绑定权限/收据/范围实际 API、状态字段和测试方法 |
| `STAGE6-BROWSER` | 保护采集器并完成真实基线正反例；固定角色、页面操作、HTTP/SSE/DOM 预期及各场景 distinct/reuse 规则 | 6B 绑定真实路由、选择器、事件和对账字段，覆盖 S6-34 历史、国际化、错误与键盘等全部变体 |
| `STAGE6-DEVICE-E2E` | 同一受保护产品采集；固定 A/B/C/D/E 输入、证据角色、业务状态和兼容对照 | 6B 绑定可观察界面，6C 落实实际事件、前后状态、收据、查询及完整驱动 |
| `STAGE6-GATE-TEST` | 固定独立复验驱动、原七反例、v2 对照、覆盖检查和报告证据 | 正式候选重跑已冻结定义 |
| `STAGE6-JVM-RECOVERY` | 真实基线认证及双 JVM 同库验证；固定主故障和逐点语义、观察时机与业务不变量 | 6A 绑定实际主/逐点驱动、队列、收据和故障位置，6C 绑定综合恢复 |
| `STAGE6-LIVE-LLM` | 负责人独立批准适用性；启用则固定已验证可访问的安全配置、实际模型和协议、预算及允许调用 | 6A 绑定业务调用、响应投影及请求计量，6C 纳入最终报告；停用须有明确批准 |
| `STAGE6-LIVE-MCP` | 负责人独立批准适用性；启用则固定真实只读配置、工具和数据边界、无外部写入预期 | 随实际批准和 6A/6C 落实业务操作与报表；停用须有明确批准，本地协议回归照常 |
| `STAGE6-REGRESSION-PROOF` | 固定第五阶段原始 14+6+19 语料、原断言和证据身份；提前完成可执行的历史采集，固定未来状态、事件、收据和查询的语义预期 | 6A 绑定逐故障点真实 JUnit 及日志测量，6C 绑定综合状态。实测 `historical-regression` 逐项匹配冻结预期 |
| `STAGE6-REQUEST` | 固定请求、排序/合并/重复输入、生命周期、预算与拒绝预期，准备 JUnit 驱动 | 6A 绑定实际任务 API、队列、事件/收据字段、测试方法及报告路径 |

| 36 个结构通过的命令 | 仍需完成的绑定或执行 |
| --- | --- |
| `BROWSER`、`CONCURRENCY`、`DB-REOPEN`、`HTTP-COMPARE`（4） | 原始夹具已归档。开工前用隔离基线完成每目标的旧浏览器断言和截图、并发单份真实 JSON、同库重开及两侧 HTTP 实测比较。分别核对命令所声明的目标、源 SHA、DB 和报告角色。旧浏览器夹具仅对应历史回归。 |
| `HTTP-SMOKE`、`OBJECTIVE-ALERT`（2） | 开工前绑定真实隔离服务地址、认证和端口，消除固定端口被旧服务占用的风险。还原目标查询验收夹具，核对前后目标、实际命令和原方法。 |
| `STAGE2-{COMMIT,EVIDENCE,ONTOLOGY,VISIBILITY}`、`STAGE3-{EVALUATION,RECOVERY,SCHEDULER}`、`STAGE4-{MANAGEMENT,PROPAGATION,RECOVERY,RULE-SAFETY}`、`STAGE5-{AUTHORITY,EVIDENCE,IMPORT,MCP-CONTRACT,PROVIDER,REPLAY}`（17） | 均可提前核对。按原阶段证据恢复独立 Java 源与输入，在隔离副本确认摘要、原方法、模块、报告路径、鉴权和只读本地协议环境；预演已可运行的历史用例，候选再按注册目标实跑。 |
| `ENV`、`EVIDENCE`、`EVIDENCE-REVIEW`、`FRONT-TEST`、`GRAPH`、`MAVEN`、`STAGE3-TERMINATION-E2E`（7） | 既有预检已验证。开工前固定工具、Java classpath 生成、Suite/方法和报告清册；归档 Maven 全 reactor XML 与逐份摘要，按同一规则自动采集候选新增套件。环境、原日志、证据索引和最终运行身份均由独立验收现场重取。 |
| `FORMAT`、`FRONT-BUILD`、`FRONT-INSTALL`、`GATE-TEST`、`INPUT`、`STATIC`（6） | 可提前固定工具及命令，确认 Spotless 覆盖、锁文件和生产构建报告、旧门禁测试范围；注册更新后的基线后，将输入和 diff 绑定到实际完整 SHA。候选按正式目标实跑并归档。 |

**延期边界。** 6A 开工前完成流程审批、真实产品采集适配独立验收、基线登记、第一层冻结及已可完成的历史/架构/门禁绑定。业务接口可先以请求、拒绝、状态、队列、收据和安全观察的契约定稿。依赖实际实现的字段名、路径、DOM、测试方法及其可执行摘要随 6A、6B、6C 完成，进入第二层前逐项收齐。保留强制字段和失败标准，草案待绑定项不会成为正式准入例外。

## 5. 实施顺序、退出及独立验证

1. **批准方案与流程。** 负责人确认两层冻结、受保护文件范围及真实条件和预算。按批准更新三份规则文件，记录指南版本和摘要；保留本方案基于的草案和批准历史。
2. **实现并独立验证最小适配。** 在原版本重放七个历史反例，再确认新版等价对照在各自的内容或总体结论等对应校验处被拒绝。原有 70 项门禁和架构回归、阶段 1–5 原环境兼容及 151 项最低覆盖检查继续通过。基线真实正例覆盖独立浏览器窗口、合法 reuse、认证采集、已提交效果经真实双 JVM 恢复。新增负例覆盖匿名或错误会话、非受管转发、错误 runId/游标、跨 frame/窗口/旧 SSE、DOM/来源错配、读期间发生写入、空泛状态、两次恢复共用证据、新旧进程/库/构建错配及版本/受保护 blob 篡改。隔离 CLI 正例退出 0 且 `nextStageAllowed=false`；真实产品预检证据与正式验收隔离。 [旧反例和 v2 重放](../../review/stage-06-gate/closeout/README.md)
3. **重新登记基线并授权开工。** 负责人确认独立适配报告、可信 SHA 和保护摘要。第一层逐项保护原 154/358/65 与 151 下限，独立 Reviewer 核对预期、可提前完成的绑定、阶段分配和开工前批准时间。完成本步才进入 6A。
4. **定稿第二层并登记候选。** 除全面预检外，负测删除第一层引用、改验收标准/条件/预算/关联、漏 Reviewer 记录、必需绑定为空、假批准/错误摘要、先登记后冻结，均拒绝。正式候选按全部适用命令实跑，继续由独立 Reviewer 判断业务覆盖与结果。

**主要风险及回退。** 受控转发可能改变 SSE、Cookie 或断开行为，使用真实请求和匿名/错路由对照复核。动态变量与同文档窗口易串场，由独立采集校验归属。最终清单存在错将实现结果当预期的风险，以第一层逐字段比对和时间记录防止。适配若独立验证失败，保留原可信 v2、原基线和阻塞状态，回退未通过的适配及流程变更，等待重新批准；已封存记录按原 SHA 保留。范围只覆盖现有 GASS 产品路径和阶段 6 profiles。

## 6. 真实服务与预算待批准

- **S6-C01 真实 LLM** 建议启用，待分别批准 provider/模型 ID 及版本、现有 SDK 协议、真实端点、出站范围、运行时凭证引用、合成输入和费用/资源上限。
- **S6-C02 真实业务 MCP** 建议排除，待明确批准适用性及理由。若启用，单独批准只读端点、工具映射、凭证引用、脱敏边界、调用次数、超时、响应与对象/关系上限及无外部写入的证据。
- **专项建议** 单次输出 8192 Tokens、每运行 50 次模型请求、600 秒活跃时长、启用总输出预留 100000 Tokens、每运行 20 个接纳的研判请求、每请求 5 次接纳委派。按每次最大额度全量预留时至多允许 12 次 8192 Token 预留，先于 50 次请求上限。确认预算组合是否覆盖所选真实场景。现有产品默认值和旧模式计量沿用；6A 新增持久化的研判/委派独立计数，Mock 用较小值分别测试耗尽及零额外副作用。 [请求计量](../../../../backend/app/src/main/java/com/trs/simulation/runtime/RunTerminationPolicy.java#L336) · [现有按轮委派](../../../../backend/app/src/main/java/com/trs/simulation/agent/HierarchicalCoordinator.java#L98)
