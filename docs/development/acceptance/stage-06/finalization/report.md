# GASS 第六阶段正式验收前集中收尾

**结论 `BLOCKED`。** 6A～6C 业务实施提交为 `5474e86bf342868ad7695e98d1bba7426c781e08`，原归档提交为 `9a644773fd603d662a1ff06004cd4594e8c4659f`。本轮在 `feat/stage-06-task-agents-workbench` 完成限范围的保护校验、两条夹具摘要绑定、工程回归及真实设备复跑。设备冻结规则出现七项批准范围以外的实际差额，分故障受管采集和若干正式绑定仍未完成。第二层交付的是核对草案，状态为 `DRAFT_BLOCKED`。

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
