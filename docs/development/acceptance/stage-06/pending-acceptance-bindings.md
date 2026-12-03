# 第六阶段正式验收前遗留事项

本页执行负责人于 2026-12-02 下达的 6B 条件式开工授权。第六阶段正式验收仍使用原有基线、冻结业务契约与强制证据要求。第二层冻结前须关闭本页所有执行绑定及兼容事项。

## 已登记的验收执行及兼容事项

| 原检查 / 断言 | 实际验证结果与证据 | 尚未完成原因 | 责任 / 最迟关闭 |
| --- | --- | --- | --- |
| E2E-N / `e2e-n-observed`、`e2e-n-unaffected-E` | 两项冻结匹配器控制输入通过。加入真实 6A 领取事件后均拒绝。完整设备综合业务验证属于 6C。 [逐项证据](6a/evidence/claim-amendment-probe.json) | 固定审计类型不支持合法 `REASONING_REQUEST_CLAIMED`。 | 负责人确认有限兼容处理，实施方落实，独立 Reviewer 复验。第二层冻结前。 |
| S6-35 / `s6-35-device-A-B-C-D-E`、`s6-35-external-import-explicit-approval`、`s6-35-observed` | 三项匹配器控制通过，加入真实领取事件后均拒绝。真实独立审批证据已归档，综合业务执行属于 6C。 [逐项证据](6a/evidence/claim-amendment-probe.json) · [审批证据](6a/evidence/approval-recovery.json) | 同一冻结审计类型限制。 | 实施方与独立 Reviewer，第二层冻结前。 |
| S6-36 / `s6-36-different-coverage-fork`；S6-38 / `s6-38-observed` | 两项匹配器控制通过，加入真实领取事件后均拒绝。完整设备综合正反例属于 6C。 [逐项证据](6a/evidence/claim-amendment-probe.json) | 同一冻结审计类型限制。 | 实施方与独立 Reviewer，第二层冻结前。 |
| 上述七个断言对应的第一层有限修订 | 独立复核原契约、拟修订逐路径摘要及冻结过渡拒绝。 [有限批准](6a/claim-audit-amendment-01.json) | 执行槽白名单排除 `eventMatch.auxiliary`，当前可信门禁无法应用已获原则批准的修订。 | 负责人明确适用方式，实施方落实受批修订，独立 Reviewer 复验。第二层冻结前。 |
| S6-18～21、S6-38、E2E-O 的 `STAGE6-JVM-RECOVERY` 对应 fault/recovered 断言 | 6A 已独立观测不同故障及审批结果。6C 用例仍按其实施检查点运行。 [研判恢复](6a/evidence/jvm-request-recovery.json) · [审批恢复](6a/evidence/approval-recovery.json) | 当前受管入口固定一次 Action 收据写入故障，不能作为各场景的独立证据。每项均需对应实际故障或运行断面。 | 独立 Reviewer 核对，实施方按批准方式补正式自动绑定。第二层冻结前。 |
| S6-02 / REQUEST `s6-02-observed` | 独立 Reviewer 核实重复命令、真实合并、预算停止，以及模型等待时可独立写入 SQLite。 [独立审查](6a/execution-binding-review.md) | 综合实证尚未完成自动门禁绑定。 | 实施方与独立 Reviewer，第二层冻结前。 |
| S6-14 / REQUEST `s6-14-observed` | 独立 Reviewer 核实同窗合并、两个因果引用、跨窗不合并、领取后新建及历史分支的同源去重。 [独立审查](6a/execution-binding-review.md) | 实证尚未完成自动门禁绑定。 | 实施方与独立 Reviewer，第二层冻结前。 |
| S6-18 / REQUEST `s6-18-observed` | 独立 Reviewer 核实入队前、领取前和领取后启动前的实际故障及双 JVM 共库恢复。 [原始观测](6a/evidence/jvm-request-recovery.json) | 自动门禁执行及类型化映射待完善。 | 实施方与独立 Reviewer，第二层冻结前。 |
| S6-20 / REQUEST `s6-20-observed` | 独立 Reviewer 核实三个独立运行跨真实 JVM 后分别批准、拒绝、过期，模拟时间和既有收据不变。 [原始观测](6a/evidence/approval-recovery.json) | 自动门禁执行及类型化映射待完善。 | 实施方与独立 Reviewer，第二层冻结前。 |

仍需业务验证或修复的行单独记录在 6A 独立审查中。对应业务要求实测通过且经 Reviewer 确认后，才可作为仅执行绑定的延期项列入上表。 [6A 独立审查](6a/execution-binding-review.md)

| 原检查 / 断言 | 实际验证结果与证据 | 尚未完成原因 | 责任 / 最迟关闭 |
| --- | --- | --- | --- |
| S6-15 / REQUEST `s6-15-observed` | 双次实际模型调度对照验证同 T1、规则先行和同优先级 FIFO。 | 正式执行与类型化映射待绑定。 | 实施方及独立 Reviewer，第二层冻结前。 |
| S6-17 / REQUEST、AUTHORITY `s6-17-observed`（各一） | 实际不同范围不合并，撤销后工具拒绝，分支仍继承各自权限。 [原始观测](6a/evidence/grant-revocation.json) | 两个验证定义的类型化绑定均待落实。 | 实施方及独立 Reviewer，第二层冻结前。 |
| S6-19 / REQUEST `s6-19-observed` | 真实研判及收据写入故障的恢复、取消后过期工具拒绝通过。 [故障证据](6a/evidence/jvm-request-recovery.json) | 独立故障到冻结断言的自动入口待落实。 | 实施方及独立 Reviewer，第二层冻结前。 |
| S6-21 / REQUEST `s6-21-observed` | 各切点历史继承与运行隔离通过，活动 lease 不随分支复制。 | 正式执行与类型化映射待绑定。 | 实施方及独立 Reviewer，第二层冻结前。 |
| S6-22 / REQUEST、AUTHORITY `s6-22-observed`（各一） | 预算及持久拒绝审计、过期版本、覆盖修订及 lease 拒绝通过。 | 两个验证定义的类型化绑定均待落实。 | 实施方及独立 Reviewer，第二层冻结前。 |
| S6-23 / REQUEST `s6-23-observed` | 未证明分流、目标时点、剩余请求及终局研判通过。 | 正式执行与类型化映射待绑定。 | 实施方及独立 Reviewer，第二层冻结前。 |

本次新增八条断言对应的独立业务结果与日志摘要见 [6A 独立审查](6a/execution-binding-review.md) 和 [业务证据](6a/evidence/business-checkpoint.json)。

## 6B 正式执行绑定

| 原验证 | 实际业务验证及证据 | 尚未完成原因 | 责任 / 最迟关闭 |
| --- | --- | --- | --- |
| `STAGE6-BROWSER` 的工作台检查 S6-04～11、S6-24～34 | 工程全量通过。S6-25、S6-27～32、S6-34 有实际 Chrome 补充观测；声明范围及冻结摘要、祖先截点和分页、事件缺口有专项回归。 [独立审查](6b/execution-binding-review.md) | 冻结场景逐项类型化原始捕获、完整浏览器和 HTTP/SSE 对账、截图及历史只读窗仍需独立验证；正式路径批准数为 0。 | 实施方按原计划 74 个物理路径登记，独立 Reviewer 核实场景和路径差异，第二层冻结前。 |
| `STAGE6-REGRESSION-PROOF` 的 6B 部分 | 后端、前端、构建、依赖方向和可信门禁测试通过。 [执行记录](6b/evidence/index.json) | 须把历史目标证明、分支、权限及 SSE 的实际证据按冻结的共享验证定义绑定到对应断言。 | 实施方按断言补齐，独立 Reviewer 逐路径审查，第二层冻结前。 |

## 6C 正式执行绑定及集中处理边界

6A、6B、6C 已取得实施检查点业务证据。第一层的 154 项检查、151 项适用必验、3 项不适用、358 条原验证关联和 65 个场景变体均按原冻结内容使用。本清单所列事项须在第二层冻结前由负责人批准集中处理并逐项复核。

| 类别 | 冻结对象 | 实际证据、差额及最迟关闭 |
| --- | --- | --- |
| 可按现行白名单补执行字段 | `STAGE6-REQUEST`、`STAGE6-AUTHORITY` 的 12 项余留断言 | 6A 已实际验证，正式驱动仍须给出请求及权限的逐项类型化输出、精确命令和产物位置。实施方按原映射提交，独立 Reviewer 于第二层冻结前审核。 [6A 审查](6a/execution-binding-review.md) |
| 可按现行白名单补执行字段 | `STAGE6-BROWSER` 74 条物理路径 | 6B 补验和 6C Chromium 已取得实际观察。按原冻结场景完善命令、夹具、DOM 和动态接口、截图、只读前后及 HTTP/SSE 对账。实施方与独立 Reviewer 于第二层冻结前完成。 [6B 审查](6b/execution-binding-review.md) · [6C 证据](6c/evidence/index.json) |
| 可按现行白名单补执行字段 | `STAGE6-DEVICE-E2E` 39 条物理路径，含 E2E-N、E2E-O、S6-35～38 | 已有主设备状态、同/异知识基线、批准/拒绝/过期、纯 ECA、真实恢复、浏览器及历史业务的独立证据。需为每个原场景提供完整原始捕获、前后状态与 preserve 对账、断言映射和夹具摘要。实施方按原业务预期配置冻结白名单中的物理路径，独立 Reviewer 于第二层冻结前复核。审计匹配限制另见下两行。 [6C 独立审查](6c/independent-business-review.md) |
| 可按现行白名单补执行字段 | `STAGE6-REGRESSION-PROOF` 跨批次共 115 条路径 | 可复用归档 JUnit 原样 110 项、银行 HTTP、目标证明、权限、来源、分支与恢复结果。对具体受信命令、方法、场景及类型化产物按原关联逐路径登记。实施方与独立 Reviewer 于第二层冻结前完成。 [累计回归摘要](6c/evidence/archived-regression.json) |
| 须有限契约修订 | 既报七项设备断言的 `eventMatch.auxiliary` | 负责人已原则认可合法 `REASONING_REQUEST_CLAIMED` 审计。该字段属于第一层语义，实际修订版本、摘要和批准记录需按规则另行登记。保持原冻结提交、开工时间及事件关键断言。负责人授权后实施并独立复验，第二层冻结前关闭。 [6A 有限变更](6a/claim-audit-amendment-01.json) |
| 须另获受保护兼容授权 | 七项已报告审计的受信类型匹配，以及 `STAGE6-JVM-RECOVERY` 共 10 条物理路径 | 现有可信审计类型集合拒绝合法 CLAIMED。固定受管恢复入口只验证原 Action 收据写入失败、事务回滚和恢复，无法表达其他实际断面。保留原断言与原始数组，并将已取得的各故障观测映射到各自验证。负责人批准必要变化后独立复验，第二层冻结前关闭。 [实际 JVM 证据](6c/evidence/index.json) |

本轮没有新增正式批准路径。可直接填写的执行槽仍需真实受管运行、前后摘要及独立身份和时间。契约和受保护的变更按上表分别审批，任何一类未关闭均不能进入第六阶段正式验收。

## 集中收尾检查点

本轮关闭两条夹具摘要路径（权限 37、研判 45），连同 G-04 原批准记入核对草案。独立复核保留两组原有 12 项正式断言 `BLOCKED`。448 条路径均保有原索引及摘要，逐条状态见本轮索引。 [路径索引](finalization/binding-inventory.json) · [批准记录](execution-binding-reviews.json)

七项领取审计已形成限范围实现及提案。当前真实设备执行同时确认其余冻结谓词的实际差额，重点为两类互斥审批事件的并列要求、T1 查询或 Master 完成的次数及设备业务标识。受管故障也仍需实际绑定各断面。正式冻结继续阻塞。 [集中收尾报告](finalization/report.md) · [独立复核](finalization/independent-review.md)

## 负责人裁决后的补验

S6-15、S6-18、S6-19、S6-20 已接入同次 REQUEST 准备执行和实际独立补充观测。整个 REQUEST 仍有六项待绑定，AUTHORITY 仍有两项。新 SQLite 记录共库双 JVM 在重开后、首次推进前清空旧 lease 的实际断面。正式受管恢复、浏览器和历史类型化证明继续在第二层冻结前关闭。七项设备审批、图查询和 Master 完成表达修订待负责人批准。 [裁决清单](finalization/device-event-adjudication.proposal.json) · [本轮报告](finalization/report.md)

## 七项限定修订批准后的现行状态

- REQUEST 和 AUTHORITY 已通过准备阶段的完整独立执行，原 16 项和 4 项断言均已进入实际绑定。原固定测试最低覆盖和审查链完整保留。 [执行批准](execution-binding-reviews.json)
- `STAGE6-REGRESSION-PROOF` 已从干净检出的准备提交完成 36 项类型化核验，110 项原样累计及 4 项补充测试通过。独立批准两条变化路径，其余原执行槽维持。 [历史实证](finalization/evidence/continuous-closeout/historical/summary.json)
- 七项设备生命周期修订已获负责人批准并过逐字段独立审查。两项导入截点的规则与真实诊断窗口一致。五项完整 T3 场景仍因原恢复排队与 Worker 完成顺序、未登记的 T3 评价事件而拒绝，待负责人裁决。 [有限修订](finalization/device-limited-amendment-02.json) · [原始差额](finalization/evidence/continuous-closeout/device-order-dispute.json)
- S6-18 的两条受管恢复断言已有干净检出的原生类型化实测。S6-19 有受管暂停和已提交 Action 后恢复的真实证据，迟到服务端拒绝还未绑定到受管运行。S6-20、S6-21、E2E-O 和 S6-38 继续要求各自的受管独立链路，冻结的 12 条断言继续保留。 [受管原始证据](finalization/evidence/continuous-closeout/managed-recovery/summary.json)
- 已完成一条实际工作台只读历史窗口的补充核验。全量浏览器仍受运行工作台只展示规则 UUID，以及冲突节点缺少单独枚举观测值约束。须处理真实可显示内容和认可的观测方式，并按原 46/14 场景补齐。 [浏览器与剩余事项](finalization/report.md)

## 剩余差异裁决后的现行遗留

| 检查或物理范围 | 实际结果 | 第二层冻结前仍需处理 |
| --- | --- | --- |
| E2E-N、S6-35、S6-38 五条 T3 事件断言 | 负责人批准范围内的五份规则已合入核对草案。普通 127 条日志及实际 S6-38 两段恢复被分别核对。T1 成功 Worker、提交、恢复入队和真实 `/resume` 全有原事件。T3 八条均关联实际授权只读证据，11 个负例拒绝。 | 登记新可信工具后，按正式窗口分别取得整套证据。 [实际修订](finalization/device-limited-amendment-03.json) |
| `STAGE6-BROWSER` 与 `STAGE6-DEVICE-E2E` | 七条独立批准的 DOM 选择器已进入草案。工作台 18 个不同冻结窗口已取得受管诊断证据，另有真实候选、规则名和设备正例。 | 工作台还有 28 窗未完整执行绑定，设备 14 窗仍需按原要求采集和对账。浏览器代理拒绝冻结流程的业务 POST，跨运行历史前态须对应当前窗口。需明确允许的受控路由和前态绑定边界。 [原始浏览器证据](finalization/evidence/final-owner-closeout/browser/index.json) |
| `STAGE6-JVM-RECOVERY` | S6-18～21 8 条冻结断言以实际工具及 Git 版本独立执行退出 0，夹具物理槽获批。S6-19 旧提案从真实进程内网关标明来源，独立于双 JVM 受管 HTTP。 | E2E-O 与 S6-38 各两条仍需把各自的浏览器断线、故障、恢复和无故障对照纳入同一次可信证明。原完整 12 条实测退出 2。 [双 JVM 证据](finalization/evidence/final-owner-closeout/recovery/exact-managed-rerun-index.json) |
| 可信迁移 | 负责人指定的 `0c70f5b` 已取得真实仓库外登记。后继工具 `765aab0` 的 Git 内容和独立回归已核对。 | 新工具含七个受保护文件变更，需负责人另行登记仓库外可信审批。 [登记与迁移](finalization/trusted-migration.registration-02.json) · [新候选](finalization/trusted-migration.proposal-03.json) |

REQUEST 16/16、AUTHORITY 4/4 与历史类型化证明 36/36 的现有范围继续适用。第二层草案状态 `DRAFT_BLOCKED`，责任为实施方补绑定、独立 Reviewer 逐窗复验及负责人确认信任边界。

## 最终执行绑定剩余项

| 冻结范围 | 缺口 | 责任及最迟关闭时点 |
| --- | --- | --- |
| S6-11、S6-34 两个 `empty-legacy` 窗口 | 空图可保存，实际场景创建拒绝空可见域或无 Agent，尚无经核验的同输入旧运行 | 负责人选择旧运行或批准最小只读产品支持，实施方与独立 Reviewer 在第二层冻结前验证。 |
| E2E-O、S6-38、S6-27 unauthorized、S6-37 银行工作台窗口 | 分组实测各自已对账，单会话故障恢复与权限窗读取跨实际步骤，银行 UI 版本落后。等待已发 GET 的同步诊断仍退出 1 | 实施方按实际 SSE 游标、DOM 版本、SQLite 和实时接口状态定位稳定采样点，Reviewer 重验同一次完整采集。第二层冻结前关闭。 |
| E2E-N 与 S6-36 同基线设备分支 | 原冻结拒绝父级 Master 记忆恢复和其后的限定事件。两窗已实跑，完整原始数组保留 | 负责人裁决最小表达差异，Reviewer 核对父运行截止、请求与任务、实际因果以及无重复业务效果。第二层冻结前关闭。 |
| E2E-O、S6-38 各两条受管恢复 | 两个真实双 JVM 实验分别取得原生 SSE 与同库状态，但尚缺各自与同一次 Chrome 的绑定。全量恢复工具复跑另缺构建日志和 XML 的真实迟到提案标记 | 实施方补齐两个现有场景的受管前端与 Chrome，并复取真实迟到提案证据，Reviewer 整体重验 12 条。第二层冻结前关闭。 |
| 后继可信工具 | `765aab0` 已登记，`f8ac927` 已独立核对 18 个保护摘要并取得真实代表证据，待独立负责人确认 | 仅按最终候选的 Git 原始摘要登记仓外批准，在用于冻结前完成。 |

四个物理槽已记录 Reviewer 及前后摘要，44/44 个适用定义静态通过。工作台和设备的动态全量定义、恢复四条及后继可信登记继续阻塞。[收尾报告](finalization/report.md) · [独立审查](finalization/final-execution-independent-review.md) · [证据索引](finalization/evidence/index.json)

## 修订执行契约的当前阻塞

两个 `empty-legacy` 浏览器断言仍为强制未验证。独立核查原始合成库及历史证据未找到合格空运行。取得带真实来源的 T0/v0 空运行后，须在原冻结两个窗口独立执行，核对历史快照、真实空图、只读和零模型调用。负责人如认定应支持实时空图，须明确产品入口及只读权限语义后针对原场景验证。其余本轮聚焦差异均取得准备阶段实证。原自动门禁保留真实 BLOCKED，拟改用第六阶段限定 A/B 准入，待负责人另行批准冻结及正式验收。[准备结论及证据](finalization/revised-acceptance-readiness.md)

## 空图两项准备差异闭合

`s6-11-observed` 和 `s6-34-i18n-keyboard-and-errors` 已在合法持久化 T0/v0 只读空运行上独立实跑，两项原冻结通过条件保持。剩余节点为负责人审批修订第二层契约及实跑正式独立验收。 [本轮准备结论](finalization/revised-acceptance-readiness.md)
