# GASS 第六阶段正式验收前集中收尾

**结论 `BLOCKED`。** 6A～6C 业务实施提交为 `5474e86bf342868ad7695e98d1bba7426c781e08`，原归档提交为 `9a644773fd603d662a1ff06004cd4594e8c4659f`。第六阶段第二层草案状态为 `DRAFT_BLOCKED`。上轮保护校验、工程回归和真实设备复跑的记录保存在前半部分。本轮审批裁决、独立补验及最新草案见「负责人裁决后的集中收尾」。

## 遗留事项

| 原验证 | 本轮落实及证据 | 第二层冻结前仍须关闭 |
| --- | --- | --- |
| `STAGE6-REQUEST`、`STAGE6-AUTHORITY` | 独立 Reviewer 核准两条 `capture.fixtures` 的原样 Git blob，实际 JUnit 16 项及 4 项分别通过。 | 驱动仍保留 10 项研判、2 项权限 `BLOCKED`。须绑定实际跨运行、时序、故障或预算证据，单项 JUnit 记录不能替代完整断言。 |
| `STAGE6-BROWSER` | 真实 Chrome 设备闭环复跑取得 HTTP、SSE、截图和历史只读观测。 | 74 条物理路径涉及的完整 46 项浏览器断言仍须逐场景运行及独立审查。`browser.mjs` 正式驱动待补。 |
| `STAGE6-DEVICE-E2E` | 最新产品复跑覆盖审批批准、拒绝及过期，同/异基线、干预对照、纯 ECA、Chrome 和恢复。另实测银行转账及重导入。 | 39 条路径对应的 14 个正式场景仍须完成受管采集及逐窗对账。七项领取改动以外另有冻结事件差额，详见下节。 |
| `STAGE6-JVM-RECOVERY` | 固定 Action 收据故障保留在它对应的断言对内，跨场景拼接及同一执行批量复用均被拒绝。已归档的独立故障运行可作为后续驱动输入。 | 12 个恢复断言必须绑定各自真实执行。目前未补齐受管入口，特别是领取后启动前的旧 lease 失效观测。 |
| `STAGE6-REGRESSION-PROOF` | 原样恢复的阶段 2～5 JUnit 夹具在当前业务源码上重新通过 110 项。阶段 1 架构、工程和构建回归通过。 | 115 条共享路径对应的 36 个类型化最低方法仍需正式执行及观察证据，冻结引用的 `ReviewerStage6HistoricalProofTest.java` 仍缺。 |
| `STAGE6-GATE-TEST`、外部条件项 | 将既有 G-04 独立批准的摘要纳入核对草案。保留 S6-C01、S6-C02、S5-C01 批准的不适用。Mock、本地协议和安全回归继续纳入。 | 所有适用命令均须使用后续实际正式验收运行生成证据。 |

448 条路径逐一核对了第一层和执行计划。已有 1 条批准，本轮新增 2 条夹具摘要批准，19 条存在明确缺失字段，406 条保留原冻结值且尚未证实全部正式执行，20 条只涉及不适用的验证。路径数不等于通过的验证数。 [逐路径索引](binding-inventory.json) · [独立批准记录](../execution-binding-reviews.json) · [遗留清单](../pending-acceptance-bindings.md)

## 设备合同差额

七项限定修改仅在原 `eventMatch.auxiliary` 追加 `REASONING_REQUEST_CLAIMED`。新校验从独立 SQLite 观测核对领取身份、轮次、版本、覆盖修订、租约、日志完整性及已记录的尝试次数。再次领取要求上一次领取的任务取消，或经同一任务派发的候选审批解除等待。保留原事件数组和所有关键事件的匹配、顺序、数量、时间、禁止条件和因果校验。 [七项差异及摘要](claim-audit-amendment.proposal.json)

本轮真实 Chrome 运行的完整事件记录表明，原七项要求同一阶段分别出现一次 `EXTERNAL_IMPORT_REQUESTED` 和 `KNOWLEDGE_APPROVAL_REQUESTED`。其中前者实际为 0 次，后者为 1 次。现有 `KnowledgeExpansionService.requestForTask()` 在同一调用中依据 `requestLimits` 二选一。多个原断言还将同一 T1 的图查询或 Master 完成事件限定为一次，但审批前后的实际活动产生了两次。逐场景索引列出原谓词、实际序号和不匹配的事件类型，其中部分为实际运行生成的规则和命令标识。公共日志仅用于定位共同冲突。要继续冻结，需负责人裁决审批生命周期、精确次数和固定标识的业务要求，并批准所需的独立预期修订。 [原始观察](evidence/device-observations.json) · [逐项差额](evidence/device-contract-gap.json)

实际双 JVM 的 `before-model` 断面存在另一个限制。事件 #13 已领取，进程中断，恢复后 #14 再领取，#16 才启动任务。这个合法重领没有中间已启动任务可供取消。门禁目前保守拒绝该断面，直到受管故障采集直接证明同一运行、同一 SQLite、两个进程间的旧 lease 失效。其他五个独立再核验断面满足新领取检查。 [独立复核](independent-review.md)

## 原始冻结与可信版本

| 对象 | 完整标识 |
| --- | --- |
| 原正式业务基线 | `5f516fb155353dcd02ff1ec3d6d8c4fca97e3f11` |
| 原可信门禁 | `6e35ba3cbbf98395efb6d10c3029e453784a04fd` |
| 原第一层冻结 Git 提交 | `78c45813ef1f356bf915c3d1df851342fb5952f0` |
| 原第一层契约 SHA-256 | `0005ce0841a1203755946da300cc2b2e3a014c09b54c2ed39dc8c0eee51dfcc4` |
| 新门禁变更提案 Git 提交 | `ed35b19749501f10d2b6d6883046d8cec8bf0aa3` |
| 第二层核对草案 SHA-256 | `966c42364831e4707c71bf316e59352ecd4e200058f6babf84ab437161049f9d` |

原可信提交是原业务基线的祖先。原基线受保护文件仍与原可信 Git blob 一致。第一层原冻结是新门禁提案的祖先，新门禁变更提交只涉及 18 个受保护文件中的 9 个，未含业务实现或正式测试变更。提案包含 18 个新 SHA-256。后续正式验收须从候选仓库外读取负责人实际确认的批准记录，并独立提供新可信完整 SHA。批准时间须在具体新门禁提交形成之后，且在第二层冻结批准之前或同时。原基线、原冻结文件、批准记录和 6A 实际开工时间均沿用原记录。 [可信迁移提案及摘要](trusted-migration.proposal.json)

- `stage6_binding.py` 验证仓库外批准和七项有限差异。`stage6_gate.py` 核对新旧 pin、Git 祖先关系和批准顺序。`capture_stage6.py` 从被测子进程环境移除两层负责人批准路径。
- `stage6_evidence.py` 核对领取、重领及审批因果。`stage6_product.py` 从实际 SQLite 日志读取领取证据，并限制固定 Action 收据故障的适用范围。
- `test_stage6_binding.py`、`test_stage6_gate.py`、`test_stage6_evidence.py` 和 `test_stage6_product.py` 增加本轮限定正反例。

核对草案保有 154 项检查、151 项适用必验、3 项不适用、358 条关联、65 个变体和 151 项最低覆盖。逐深度比较确认仅有可信迁移提案、七条辅助事件修订及三条已核准夹具摘要相异。可信规格重新核对了阶段 1～5 原准入材料和累计覆盖。静态预检有 40 个验证定义格式通过，工作台、设备、JVM 恢复和共享历史证明四个验证因缺失夹具摘要被拒绝。静态预检只衡量定义格式。草案仍缺正式输入。 [核对草案](check-manifest.draft.json) · [SHA-256](check-manifest.draft.sha256) · [静态预检](definition-preflight.json)

## 回归与留档

| 回归 | 实测结果 |
| --- | --- |
| 后端 `mvn verify` 与 Spotless | 212 项通过，四个 Maven 模块成功，退出 0。 |
| 前端 `pnpm test`、`pnpm build` | 91 项通过，生产构建退出 0。构建报告一个组件产物超过 500 kB 的既有警告。 |
| 架构 | 依赖方向 `bootstart → app → common`，检查退出 0。 |
| 归档阶段 2～5 原样累计 | 33 个恢复 Java 夹具源码与归档逐字节一致，110 项通过，退出 0。首次复跑给合成帐号传入错误本地夹具值产生 HTTP 401，恢复原配置后原命令全通过。 |
| 门禁 | 原有覆盖和新增专项合计 105 项通过，实施方及独立 Reviewer 各自退出 0。 |
| 完整隔离 CLI | 原基础设施 27 个报告，真实 GASS 设备样例 7 个报告。独立核验两次运行均使用 18 个原始 Git blob。两个正例实际退出 0、`nextStageAllowed=false`，其余按对照预期拒绝。真实样例覆盖缺失或跨运行前态、伪造设备日志来源、截断数组和错误负责人批准。 |
| 当前真实设备和银行复跑 | 两个独立驱动均退出 0。设备同基线干预 T3/v6，C 恢复；未干预 T3/v4，C 停止。跨知识基线标记不可直接比较。银行保留转账、守恒及重导入来源保护。 |

[独立专项复核](independent-review.md) · [实际命令、证据及索引](evidence/index.json) · [设备浏览器截图](evidence/device-verdict.png) · [银行原始观测](evidence/bank-observations.json)

## 负责人裁决后的集中收尾

**当前结论仍为 `BLOCKED`。** 本轮复核了正常审批、拒绝、过期与恢复链路。已观察链路中未确认需要修改产品的缺陷。准备提交 `f6774146872415ad112eb7645db86a8706ce1ccd` 增加实测绑定和测试观测，保留生产源码及 18 个受保护 Git blob。

### 七项设备断言的裁决与待批准修订

| 事件 | 独立业务判断 | 请求负责人批准的最小修订 |
| --- | --- | --- |
| 审批请求 | #44 的外部候选点查与 #46 的审批请求使用同一来源、Worker 子任务和候选。#52 进入持久等待，#53 是授权操作员对 #46 的裁决，#54 只导入一次。真实拒绝和过期均停在 T1/v2，导入和激活次数均为 0。历史与当前的请求事件是互斥表达，现有流程已保留原审批职责。 | 七项新生命周期场景各要求一次 `KNOWLEDGE_APPROVAL_REQUESTED` 和同身份的裁决与效果。保留旧流程的历史兼容验证。禁止新旧事件双记、串运行、错候选、越权审批与重复导入。 |
| T1 图查询 | #37 为 v2/覆盖修订 0 的 A/B/C 依赖查询。#62 是获批后 v3/新覆盖修订上的 C/D 激活前读取。两个调用的授权、目的、父子任务、范围、有效参数及证据版本不同。外部批次的 PARTIAL 与本地查询的外部覆盖 UNKNOWN 各有独立含义。 | 七项均精确核对依赖查询。五项 T3 闭环分别核对一次获批后的 C/D 读取、D→C 关系及和同一有效任务收据的关联。两项 T1/v3 的独立观察截止于导入/分支点，保留零提前读取和零激活。 |
| Master 完成 | #32→#50 的任务结束于 v2，后续请求仍等待审批。#57→#73 的另一个任务属于同一持久请求和轮次，从 v3 到 v4。#81 是唯一的持久请求完成。T3 评价有独立轮次。 | 五项完整闭环按获批后重领的请求、轮次、任务和租约匹配最终任务。每个任务只接受一个合法终态，取消重试和评价任务不能满足设备业务完成。保留唯一激活及业务收据。 |

待批记录列明七条检查与断言的原谓词、独立要求、实际原始序号、冻结不变量和正反例。实际运行 UUID 仅作为证据，通过实际建模和收据身份绑定规则实例及命令。七项已认可的领取辅助事件修订仍按原提案登记，原冻结第一层及批准历史保留。新增表达修订均待负责人明确批准。 [七项逐条修订提案](device-event-adjudication.proposal.json)

### 实测执行绑定和剩余项

- **REQUEST。** 新驱动保留原 16 个 JUnit 方法，同时运行同优先级快慢模型和取消后迟到服务端 Action 两个对照。S6-15 保存实际两组 T1 FIFO 轨迹。S6-18 复现匹配入队前、入队后领取前和领取后首次启动前，另设同一场景不注入故障的独立运行。S6-19 包含研判中暂停/重启和 Action 已提交后恢复、旧工具拒绝。S6-20 重新执行同库双 JVM 中三个不同的审批运行。四项补充证据进入核对草案对应的执行定义；整个 REQUEST 仍有 S6-02、S6-14、S6-17、S6-21、S6-22、S6-23 六项未闭合。
- **AUTHORITY。** 两项冻结断言仍待接入完整命令。真实授权撤销的复跑再次观察到当前运行对象权限收缩、工具拒绝、父子授权隔离以及无新增业务收据。S6-17 仍需合并同次相同合并键不同权限和证据访问负例。S6-22 仍需统一绑定独立预算、规则预算及旧版本、覆盖修订和 lease 的拒绝证据。
- **受管 JVM 恢复。** 新实际证据从两个 JVM 读取同一 SQLite 的进程与文件身份、前态、重开后首次推进前、恢复后四组信息。领取先于模型的断面实测旧 lease 已清空，原请求和轮次保留。现有正式恢复入口仍只有固定 Action 收据场景，需要为其余冻结恢复断言绑定各自故障和对应证据；本批原始观测不映射为 12 项正式覆盖。
- **浏览器及设备。** 复跑真实 Chrome 的权限和证据工作台对照，已取得同运行 HTTP、SSE、页面、时钟和数据库对账。原 46 个工作台与 14 个设备断言仍缺逐窗正式执行定义，设备还依赖待批差异。完整浏览器和较早历史样例均保持独立。
- **历史共享证明。** Reviewer 重新核对原归档 44 份字节摘要及 14+6+19 个目标证据投影。现有素材可支撑 10 个具体验证方法的重新执行映射，覆盖路径范围、外部点查、历史分支和来源保护。正式套件仍需落实 36 个固定方法、逐方法本轮 `STAGE6_MEASUREMENT`、实际 `state.json` 和对应原始来源。

优先补齐现有 profile 可表达的 JUnit、HTTP/SSE、DOM、SQLite 和收据。剩余复杂证据应在相同原始标准下，由经批准的独立执行与 Reviewer 按本次源码、运行、故障和原始证据逐项绑定。是否需要兼容调整应以这些已登记的缺口为限。151 项适用必验及 3 项不适用保留。 [逐路径索引](binding-inventory.json) · [本轮索引](evidence/index.json)

### 可信版本

可信候选仍为 `ed35b19749501f10d2b6d6883046d8cec8bf0aa3`，原 34 次隔离 CLI 继续适用。本轮使用 18 个原始 Git blob 对实际 Git 祖先关系执行结构预检。同一业务基线和第一层冻结链的结构正例通过，缺失外部迁移输入、候选自报 pin、将业务提交作为开工基线、以及批准早于工具提交四个反例均拒绝。结构测试使用内存测试参数，实际迁移仍须独立负责人记录。 [结构预检](evidence/migration-structural-preflight.json)

### 最新草案及复跑结果

- 独立 Reviewer 在干净检出的准备提交上核对了隔离执行 `fdbed01dfcbe47a5a090e04c7ee91d1d`，批准 REQUEST 的 `argv`、`fixtures`、`suites` 三个路径。六笔审查记录对应五条不同路径，REQUEST 夹具摘要沿原批准形成复审链。448 条延期路径范围保留。本次实测 18 个 JUnit 方法通过，完整 REQUEST 退出 2。原 40 项静态定义通过和四项静态定义拒绝保持。 [独立复核](independent-review.md) · [执行绑定批准](../execution-binding-reviews.json) · [当次实测](evidence/arbitration-execution/execution-summary.json)
- 完整后端复跑 212 项通过，Spotless 和模块构建通过。门禁全量复跑 105 项通过。真实 Chrome 及授权撤销独立驱动退出 0，保留原始观测及日志摘要。既有前端、累计回归和隔离 CLI 的历史结果保留。 [证据索引](evidence/index.json)
- 本轮第二层核对草案 SHA-256 为 `62e54e96492f8aed9618b0880ccd4779656bc1cb63b17ff1fcab9dcb5dcc85ab`。草案仅合并已审查的物理绑定，保持新增设备语义裁决为单独提案。 [最新草案](check-manifest.draft.json) · [SHA-256](check-manifest.draft.sha256)

## 七项有限修订批准后的连续收尾

负责人已经批准七项设备生命周期规则的限定调整。独立 Reviewer 逐字段对比原第一层 14 个设备断言，确认改动只出现在批准的七个断言。去掉互斥旧审批请求的必现规则，加入同一类型的禁止规则，保留已批准的领取审计并添加固定生命周期标识。其余规则、状态预期、禁止条件及 preserve 保留。匹配时从受管 SQLite 读取实际规则发布 ID、审批和导入身份、任务、Action 收据及授权，使用完整原始事件校验同一研判请求的有效阶段。原契约、开工时间和治理记录均保留。 [有限修订与摘要](device-limited-amendment-02.json) · [设备复跑及反例](evidence/continuous-closeout/device-lifecycle-verification.json)

实测分别使用独立的导入截点和完整闭环运行。T1 导入截点的完整事件匹配通过。五个 T3 规则在完整日志的 #79 仍拒绝。冻结顺序要求先排入恢复动作、再处理激活领域事件、最后完成激活 Worker，实际先完成 Worker，随后排入恢复动作并处理领域事件。实际恢复规则仍指向 #67 激活状态变更，T1 时点、权限和最终状态保持。T3 另有原期望未列举的评价轮次事件。两处均保留原判定，待负责人明确裁决，独立执行没有过滤这些事件。 [原始差额](evidence/continuous-closeout/device-order-dispute.json)

REQUEST 和 AUTHORITY 两个定义已经完成本次独立执行绑定。干净检出 `f80b0b15fb4de8e32b10250b86940724fb835975` 上，REQUEST 通过 27 个 JUnit 用例及全部 16 个冻结断言，AUTHORITY 通过 10 个 JUnit 用例及全部 4 个冻结断言，均退出 0。五条槽位的前后摘要及独立批准沿原始记录追加。验证涵盖同窗请求源键与因果、阻塞调用期间独立 SQLite 写入、权限收缩、待审批的已回答目标仍待处理、各预算和过期提案拒绝。 [审查链](../execution-binding-reviews.json) · [REQUEST 原始证据](evidence/continuous-closeout/request/review-summary.json) · [AUTHORITY 原始证据](evidence/continuous-closeout/authority/review-summary.json)

一个受管历史场景已在实际 Chromium 复跑。CDP、完整 19 条 HTTP 转发和前后 SQLite 一致。只在同运行、相同观察窗、实际 GET 及只读数据库对账下支持 `workbench` 和 `reasoning-requests` 两条读模型路径。POST、跨运行及未知路径均拒绝。该验证为补充，不替代整组 46 个工作台、14 个设备窗口。 [真实历史窗口](evidence/continuous-closeout/browser-history/managed-history.json)

### 受管恢复与门禁迁移

使用干净检出 `23d6c43dfa6d63939f9d0243267f2356fdeabd50` 从 Maven 实际编译的应用验证 S6-18。两个分别受管的真实 JVM 监听和进程为 58796、46308，复用同一隔离 SQLite 文件身份。在不同运行中捕获入队前、领取前、领取后首次启动前的三处故障，以及同一场景的无故障对照。旧 lease 在重开且尚未推进时清空，恢复沿原请求、轮次、队列和收据继续。重复效果、错误重试命令及错配请求均拒绝。S6-19 的已提交 Action 及暂停也有单独实测。其旧提案到达服务端后被拒绝仍缺本受管链路证据。原完整 12 个恢复断言经精确回读依然拒绝复用已采集的子集。 [实际捕获摘要和类型化证据](evidence/continuous-closeout/managed-recovery/summary.json)

新可信候选为 `0c70f5bce3fa69ab3a42261175b00db91013a377`。18 个原始 Git blob 经两组完整隔离 CLI 核验，总计 34 次，两个正例均退出 0，各反例按预期退出，所有报告保持 `nextStageAllowed=false`。保留原业务基线及第一层冻结 Git 祖先链，独立实际核对新可信候选和准备提交的 Git blob 一致。六个迁移结构反例覆盖候选自报可信、侵占原基线、缺审批、错误精确修订摘要、审批早于提交和其他冻结范围变化。正式可信确认仍按仓库外实际记录执行。 [新可信候选及摘要](trusted-migration.proposal-02.json) · [隔离 CLI](evidence/continuous-closeout/trusted-cli/summary.json) · [迁移结构核验](evidence/continuous-closeout/migration-checks.json)

### 完整浏览器绑定的实际阻塞

独立浏览器与源码对照发现，冻结 `workflowLabel` 要求在运行工作台观察到规则名称 `propagate-b` 或 `request-backup`，现有工作台显示的是运行时规则 UUID 及修订号。冻结 `proofResolution` 要求 DOM 观测值精确为 `CONFLICT`，实际节点的完整文本为 `CONFLICT · SCOPE_CONFLICT …`，当前允许的物理槽只提供选择器，现有 DOM 没有单独的枚举节点。未用其他页面、截取字符串或放宽判据替代。完整工作台及设备的正式窗口仍待完成。此次请求的七项领域事件修订范围不包含这些展示差异。

### 历史类型化证明与最新草案

可信工具在干净检出 `98ce949915325b9adff4983eadfde80631bdf99e` 上执行了 36 个固定历史方法，全部通过。先实际复跑 110 个原样累计及 4 个补充用例，再运行当前 JVM、SQLite、Chrome、SSE 和银行等原始观察。独立 Reviewer 核对 50 个夹具摘要、原始命令与输出、36 项唯一测量及断言引用。删除观测和使用不相关运行的反例均已拒绝。正式运行应从候选 Git blob 恢复 `review-fixtures/stage-06/ReviewerStage6HistoricalProofTest.java` 的同字节文件到冻结的 `backend/bootstart/src/test/java/com/trs/studio/ReviewerStage6HistoricalProofTest.java` 路径，再独立核对摘要。该恢复只发生在隔离验收 checkout，由可信采集器按批准夹具放行。 [历史执行摘要](evidence/continuous-closeout/historical/summary.json)

最新第二层核对草案状态为 **`DRAFT_BLOCKED`**，SHA-256 为 `915bce6e78d5d60fcaa6220d294570a0ce0a882e89f5edf4675f29ebafc0ff56`。保留 154 项检查、151 项适用、3 项不适用、358 条关联、65 个变体及 448 条执行路径。42 个适用验证定义通过静态预检，工作台、设备两个定义仍被拒绝。受管恢复静态定义已具备夹具，但原 12 条的完整运行覆盖仍不足。14 笔独立审查记录对应 10 条不同物理路径，旧记录与路径前后摘要均在案。 [核对草案](check-manifest.draft.json) · [逐路径索引](binding-inventory.json) · [静态预检](definition-preflight.json)

工程回归通过后端 214 项、前端 91 项和门禁 110 项，生产构建、Spotless 与模块架构检查均通过。原有 105 项门禁覆盖保留。完整设备序列、浏览器窗口和剩余受管恢复断言仍须完成，故当前阶段保持 **BLOCKED**。 [总证据索引](evidence/index.json)

## 剩余差异裁决后的状态

**`BLOCKED`。** 第二层草案保留 154 项检查、151 项适用、3 项不适用、358 条验证关联、65 个场景变体及 448 条物理路径。42 个适用定义通过静态预检，工作台及设备两个定义仍有未完成的执行字段。原 REQUEST 16/16、AUTHORITY 4/4 和历史证明 36/36 的定义、绑定及历史实测记录保留。正式验收仍须在实际候选上运行。 [最新草案](check-manifest.draft.json) · [路径清单](binding-inventory.json) · [静态预检](definition-preflight.json)

### 设备五项与工作台

五项 T3 断言按负责人授权增加单一固定模式。该模式允许 Worker 完成先于同 T1 的恢复调度，同时把任务和恢复域事件绑定到已提交的同一 Action 及原因果坐标。保留完整事件、T2 调度、重复效果拒绝和 T3 之前队列完成。T3 八条新增业务审计均属于对 C 的一次只读评价，核验了实际任务权限、版本、覆盖修订、证据指纹、真实查询引用及终局零待办。普通 127 条完整日志通过限定匹配。错误时点、错误上下文、陈旧覆盖、重复证明和额外 Action 等 11 个反例被拒绝。原始失败的完整事件和两个 T1 导入截点保持原样。 [有限修订](device-limited-amendment-03.json) · [事件实测](evidence/final-owner-closeout/stage6-t3-results.json)

S6-38 有两个真实且不同的恢复断面。Action 提交、原 Worker 尚未完成时中断的运行证明旧任务被取消、同一持久请求重领、已生效 Action 的唯一收据保留。另一运行从完整 T1/v4 检查点重开同库，原 Worker 成功 #71、恢复规则入队 #79，实际 `/resume` 写入 T1 #83，随后到 T3/v6。第二次运行复算原 before/after 及 preserve 的运行 ID 和关系通过。两次执行分别留存，原冻结成功 Worker 不用取消事件替代。 [中断恢复](evidence/final-owner-closeout/recovery/device-resume-s638-v2/device-resume-observations.json) · [T1 续演](evidence/final-owner-closeout/recovery/device-resume-s638-settled/device-resume-observations.json) · [状态对账](evidence/final-owner-closeout/stage6-t3-settled-state.json)

工作台从现有已授权的工作台接口读取运行真实规则快照，只展示 `id/revision/name` 投影。事件按该运行及规则 ID、修订号定位，旧记录或未知修订保留 UUID。目标状态和原因各自可见，范围、证明类型和绑定终点使用冻结契约值。候选预览和图谱详情直接展示已授权对象的名称。Chromium 实测了 `propagate-b`、`request-backup`、`CONFLICT` 及 D 审批前后的名称。独立 Reviewer 批准七条 DOM 选择器，各自已登记前后摘要。工作台 **18/46** 个不同冻结窗口有受管实证，余 **28** 个仍缺完整绑定。设备 **14** 窗口整体仍未完成。 [Chromium 证据及原始文件](evidence/final-owner-closeout/browser/index.json) · [独立复核](owner-closeout-independent-review.md)

### 恢复绑定与可信版本

S6-18、S6-19、S6-20、S6-21 的 8 条原断言已在 `765aab0c495d0f27be3e922d81f5ab8e9d3af625` 干净隔离执行中通过。S6-19 的迟到请求单独由真实 Spring JVM 向原生产 `HierarchyHost.execute` 提交，旧 lease 被拒绝且状态、收据保持；该来源与受管 HTTP 恢复分开登记。批准、拒绝、过期使用不同运行，四个分支切点使用不同子运行。独立 Reviewer 已批准恢复夹具路径。全量 12 条另在不同双 JVM 和同库上执行并退出 2，未出具类型化正式报告。E2E-O 和 S6-38 的各两条依赖完整受管恢复与浏览器证据的断言尚未绑定。两项各自已有真实业务及 Chromium 对照，可用于后续受管连接。 [原 8/12 隔离实测](evidence/final-owner-closeout/recovery/exact-managed-rerun-index.json)

`0c70f5bce3fa69ab3a42261175b00db91013a377` 已按本轮明确批准登记。仓库外记录实际写入时间 `2026-12-02T14:51:35.105311+08:00`，独立校验了全部 18 个受保护文件、原第一层摘要以及 Git 祖先关系。后继 `765aab0c495d0f27be3e922d81f5ab8e9d3af625` 含 T3 和恢复的七个必要受保护文件差异，已完成独立实测，仍须重新登记仓库外可信身份。原基线、原第一层和开工时间完整保留。 [实际登记](trusted-migration.registration-02.json) · [后继候选及 18 个摘要](trusted-migration.proposal-03.json)

### 剩余准入阻塞

受保护浏览器代理的业务写入白名单拒绝正式浏览器中的目标预览、审批、权限及分支操作。普通工作台历史观察在切换运行后仍使用上一个窗口的身份作为前态。真实浏览器业务执行及隔离诊断证据已归档。要关闭余下窗口，需确定这些业务路由允许的最小受管范围，并按当前观测窗口绑定正确运行；也需确认负责 E2E-O 和 S6-38 的浏览器断线、单独故障、同库及对照是否可纳入同一可信采集链。上述信任边界变化留待负责人一次确认，原保护与缺证拒绝继续生效。正式设备逐窗的完整事件、前后态及 preserve 仍须独立采集。 [遗留明细](../pending-acceptance-bindings.md)

本轮最新业务展示提交为 `1ac0c9b4440985d133b93ddcfc18d838c0edf9e0`，独立工作台驱动提交为 `ad0a9759614799a158b87bd2cb225c83c7c9f15c`。常规后端 215 项、带独立旧提案夹具隔离后端 216 项、前端 94 项及受保护工具 111 项通过，Spotless、架构与生产构建通过。新工具实际 Git 字节复跑了 27 条原隔离 CLI 和 7 条真实设备隔离 CLI，正反例退出码符合预期，`nextStageAllowed` 均为 `false`。新增归档中使用工具目录别名的文件同时记录原始和归档 SHA-256。 [证据索引](evidence/index.json)

## 最终执行绑定与可信登记

负责人本轮明确批准 `765aab0c495d0f27be3e922d81f5ab8e9d3af625`。仓库外批准于 `2026-12-02T16:06:41.092313+08:00` 实际登记。独立 Reviewer 于 `16:10:16.799057+08:00` 重新核验 18 个 Git blob、祖先关系、第一层原冻结和已批准的五项 T3 边界。实测拒绝早于工具提交的批准、错误修订摘要及候选内批准。前一可信登记和实际业务开工时间仍可独立查证。 [登记记录](trusted-migration.registration-03.json)

本轮代理只按真实工作台方法和完整路径模板转发到该轮托管的环回 JVM。实测登录和认证失败都来自真实后端，历史窗发出的业务写入返回 405，未转发且 SQLite 前后相同。工作台正常审批保留原始请求、响应及摘要，同一候选重试只生成一个导入事件。写证据同时核对 Chrome frame、loader、时间窗、代理转发标识、真实 JVM、会话摘要和原始正文。历史窗保持只读直到独立末态采样完成。 [代理复核](evidence/final-execution-binding/proxy/review.json) · [历史复核](evidence/final-execution-binding/history/independent-review.json)

跨运行采样使用各窗口选中的实际 run ID。独立复测覆盖从设备切到另一个信息图谱运行的历史读取，保留 26 条 GET 和同运行的原始历史前后态。故意引用前一个运行、以及结束标记后在观察尾段发送写入均被拒绝。实际 REST 抓取与同 T1 审计日志交错时，完整 SQLite 状态与 HTTP 正文仍须相等，日志须连续且属于同一运行。查询线程结束还须保有相同输入和输出版本及空 Action 收据。外部查询审计仅承认冻结的只读测试来源、当前版本和合法授权。真实状态、时点、运行、父子坐标差异及日志缺口均继续拒绝。

`s6-11-observed` 与 `s6-34-i18n-keyboard-and-errors` 的独立输入要求实际空图运行。真实隔离 JVM 可以创建空世界，创建带空可见域的场景返回 `400 Invalid agent visibility/budget`，未落库场景或运行。独立复核还确认了零 Agent 和清空已有场景世界均被拒绝，既有归档未发现可复用的合法空图运行。保持原输入和通过标准，留待负责人决定提供有来源的旧版空运行资产，或单独批准真实产品支持此类只读空运行。 [真实入口复现](evidence/final-execution-binding/empty-workbench/real-response.json)

`s6-36-same-baseline-fork` 在真实父运行导入检查点 fork 后，分支 #5 的 `TASK_MEMORY_RESTORED` 精确还原父运行 #51 的 `MASTER_REVIEW`，而原冻结仅登记两条 Worker 的记忆恢复。分支 #8 领取、#34 请求完成和随后 T3 本地评价也超出已批准的有限修订范围。原始事件和冻结匹配规则保留，等待对该独立分支的具体表达作限定裁决。

受管 E2E-O 和 S6-38 的独立后端轨迹已验证实际故障、双 JVM 退出重开、同 SQLite、独立无故障对照、原生 SSE 和五个唯一业务收据。E2E-O 为真实提交后写失败 HTTP 500，游标 72 至 133；S6-38 为已完成 T1 工作交接，游标 82 至 128。两条均 T1/v4 至 T3/v6。原正式恢复配置仅登记 backend，`verify_runtime` 要求服务键与冻结定义完全一致，`reasoning_recovery_facts` 因而仍只接受具备全部已绑定来源的前八项。最小下一步是只为 E2E-O、S6-38 的恢复断面复用已冻结工作台的受信前端和 Chromium 服务，在同一受管执行和运行/SQLite 上取得前后浏览器边界与事件游标。保留双 JVM 实际故障、原始 HTTP/SSE、状态与收据的原校验，禁止分离的浏览器运行抵偿这四项。 [双 JVM 独立复核](evidence/final-execution-binding/recovery/independent-review.json)

### 最终预检与待裁决事项

| 范围 | 实际结果 | 尚待关闭 |
| --- | --- | --- |
| 工作台 46 个冻结窗口 | 分组对账覆盖 44/46。单次 Chromium 执行了同一组 44 窗，驱动退出 0，采集约 368 秒。44 个冻结投影均匹配，严格观察对账通过 40/44 | 两个空图窗口缺合法运行。单会话中 E2E-O、S6-38、未经授权的 S6-27 遇到 REST 与业务状态或审计事件交错，银行窗口的 DOM 仍显示 v0 而实际状态已到 v1。等待在途 GET 后重试仍遇真实状态跃迁及 SSE 超时。 |
| 设备 14 个冻结窗口 | 14/14 在同一次隔离执行中采集完整，12/14 通过全部类型化断言 | `e2e-n-device-drive-and-fork`、`s6-36-same-baseline-fork` 仍因同基线分支的实际恢复事件被原冻结匹配拒绝。两窗保留完整事件、前后态和原失败。 |
| 受管恢复 12 条 | S6-18～21 已有 8/12 正式绑定。两项剩余场景各有独立双 JVM 后端证据 | E2E-O 与 S6-38 各两条缺同一 Chrome 跨进程证据。原完整 12 条采集退出 2。新版精确隔离复跑另在确认迟到提案的原始 JUnit 标记时退出 2，216 项 Maven 测试通过，标记在构建日志和 XML 均未采获。独立后端双 JVM 补证到达正式验证器，也因缺同次 Chrome 被拒绝。 |

工作台下一次补采应让具体窗口等待实际 SSE 对应游标、当前 DOM 版本和同一运行的稳定 REST 快照后再标记证据，保留标记前的全部请求、响应和事件。对两个空图窗口可提供可核验旧运行，或只批准真实产品支持不执行模型的空图只读运行。对两个同基线分支，若独立复核确认没有遗漏工作和重复效果，可按父运行截止序号、请求与任务身份限定匹配父级记忆和后续真实事件。恢复只需让既有正式驱动在 E2E-O 和 S6-38 两种故障中分别启动现有受管 Chromium 与前端，保持实际 SQLite、运行、游标和两个 JVM 的绑定。迟到提案标记需从同次隔离 Maven 日志及 XML 一致取得，原方法及其断言保持。

四个物理槽由独立 Reviewer 逐路径签发。44/44 个适用验证定义现在通过静态预检。实际缺口仍按原门禁拒绝。上一轮 REQUEST 16/16、AUTHORITY 4/4、历史类型化证明 36/36 及 110 项原样累计回归的定义与已批准夹具未变。正式验收时仍需按正式候选实际重跑。总范围保持 154 项、151 项适用、3 项不适用、358 条关联、65 个变体以及 448 条执行路径。

工程回归通过后端 215 项、前端 94 项、生产构建、Spotless、架构检查和新工具精确 Git 字节的门禁 118 项。前一保护文件提交 `83e887ff0187ac65a47f3019122ef0a2efe67ab2` 的原 27 条与设备 7 条隔离 CLI 正反例退出均符合预期，最终采集等待提交另由精确 Git 字节运行门禁与代表性真实浏览器检查。后端及前端生产代码本轮无变化。

已登记可信版本仍为 `765aab0c495d0f27be3e922d81f5ab8e9d3af625`。后继提案 `f8ac9272541f02c22723c261842bef182a02de40` 相对该版本修改九个受保护文件，独立核对全部 18 个 Git 原始文件摘要。可信身份实测拒绝用既有批准验证后继工具。预检以内存测试记录验证结构兼容，未生成负责人批准。第二层草案 SHA-256 为 `693e2d41eaf61faa171d3bcfa3addd677b02ffd66af10799d9f9931e07a2f2c8`。当前状态 **BLOCKED**。[逐路径索引](binding-inventory.json) · [预检](definition-preflight.json) · [独立复核](final-execution-independent-review.md) · [后继工具摘要](trusted-migration.proposal-04.json) · [证据索引](evidence/index.json)

## 验收机制收敛后的准备状态

**BLOCKED**。修订覆盖映射包含 123 项 A、28 项 B 和 3 项原批准不适用。按同一冻结逻辑复验工作台四个单会话差异、设备两个同源分支、四条跨两 JVM 同 Chrome 恢复和真实迟到 Action，保留全部原始证据及旧门禁拒绝。仅 `s6-11-observed`、`s6-34-i18n-keyboard-and-errors` 未找到满足原空图输入的真实历史运行，阶段准备仍缺两条强制证据。已登记原工具 18 项摘要与准备提交一致，后继工具保持独立辅助身份。原门禁独立执行报告为 BLOCKED/2、`nextStageAllowed=false`。[修订准备结论](revised-acceptance-readiness.md) · [执行映射](revised-acceptance.draft.json) · [契约摘要](revised-acceptance.bundle.sha256)

## 空图能力补充及最终准备

两项原冻结空图窗口在最终业务准备提交 `a09f5284e6a1021864ac866e9accf38329d1557f` 上经真实 Chrome 和独立 Reviewer 复验闭合。后端 218 项、前端 97 项、原样累计回归 110 项、可信工具 111 项及生产构建通过。辅助 118 项的差异另有独立核对。现为 **READY_FOR_REVISED_ACCEPTANCE_FREEZE**，原自动门禁实际状态仍为 BLOCKED。 [准备结论](revised-acceptance-readiness.md) · [原始证据](evidence/empty-graph-preparation/index.json)
