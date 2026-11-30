# 第六阶段 Stage Gate 证据验证专项架构调整方案

**状态为设计待批准。** 处理范围为两轮独立验证后仍开放的 `S6-GATE-INFRA-001`（MAJOR）。`S6-GATE-INFRA-002` 的总体结论一致性及 `S6-GATE-INFRA-003` 的工具字节核验，按已关闭缺陷保护。

本方案以第二次失败候选 `e76a4f2a25e6d256308fbdaecd0162fe75872fd9` 和专项评审归档 `7e886460b95563bab8a82645657339c8d80b12b8` 为依据。归档以失败候选为直接父项。核对两边的源文件和 12 个受保护工具的 Git blob SHA-256，一致。重新核对 71 项归档副本及其源文件、两轮共 773 项原始证据摘要。评审工具验证使用独立检出，开发工作区原有的进度改动和第二轮独立验收材料保留。此处候选用于复现与设计，不登记为阶段6正式基线。

[开发实施指南 V3.0 §11.0](../../../GASS_AI开发实施指南.md#110-开工准备与门禁适配) · [独立验收指南 V3.0 §9.0](../../../GASS_AI独立验收指南.md#90-开工前验收基础设施冻结和证据) · [获批适配方案 1.1](gate-adaptation-plan.md) · [补充批准](gate-adaptation-approval.json) · [首轮报告](gate-adaptation-verification.md) · [第二轮报告](https://github.com/czhcc/gass/blob/7e886460b95563bab8a82645657339c8d80b12b8/docs/development/acceptance/stage-06/gate-verification-02/review.md) · [专项评审归档](https://github.com/czhcc/gass/tree/7e886460b95563bab8a82645657339c8d80b12b8/docs/development/review/stage-06-gate)

## 1. 现有执行链和根因

`stage_gate.evaluate` 先核对批准输入、候选与独立工具，检查资产索引、评审总体/逐项结论及前置记录，再调用阶段6的 `verify_commands`。后者匹配每个 `(verificationId,target)`，由 `verify_command_record` 校验隔离 checkout、捕获身份、日志、步骤和报告路径。现有代码随后检查 JUnit/断言、调用 `verify_runtime_reports`，再对照 profile 的证据类别和 Reviewer 的检查引用。以下缺口出现在执行身份和资产来源已核验之后。

| 缺口 | 实际路径与后果 |
| --- | --- |
| 浏览器观测粒度 | `runtime_steps` 每周期启动一个 CDP 观察端，执行整条命令，最后采一次 DOM 和后端状态。观察端使用请求编号关联 HTTP 与 SSE，尚无每场景的导航事件及观测窗口。冻结层只要求场景 ID 集合等于断言 ID 集合。 [采集](../../../../scripts/acceptance/capture_stage6.py#L239) · [CDP](../../../../scripts/acceptance/stage6_browser_observe.mjs#L17) · [冻结关联](../../../../scripts/acceptance/stage6_gate.py#L306) |
| 浏览器场景匹配 | `verify_runtime_reports` 把本周期的一份网络观测和 DOM 交给 `check_browser`。后者按场景找到 `httpRef/sseRef` 并比较状态字段，无需证明引用属于该场景的一次实测。两个场景可引用同一导航后的同一对 HTTP/SSE 和同一 DOM。 [运行报告](../../../../scripts/acceptance/stage6_gate.py#L470) · [场景循环](../../../../scripts/acceptance/stage6_evidence.py#L89) |
| 非 runtime 的状态证据 | `STAGE6-REGRESSION-PROOF` 冻结要求 `TEST_REPORT`、`ASSERTIONS` 和 `STATE_TRACE`，其注册没有受管 runtime。`verify_runtime_reports` 在解析状态内容前返回空结构。之后按类别、路径和哈希核验，非 JSON 占位文件可透过该路径。 [注册](../../../../scripts/acceptance/stage6_verifications.json#L145) · [返回分支](../../../../scripts/acceptance/stage6_gate.py#L434) · [命令核验](../../../../scripts/acceptance/stage6_gate.py#L634) |
| 断言支持关系 | `verify_assertions` 将 `id+PASSED` 归到报告路径。`verify_commands` 检查命令证据和检查引用有交集，再核对断言报告中的 ID。浏览器补充比较有观测的场景 ID。协议补充检查交易 ID 属于当次获批调用。JVM 已校验整个恢复结果，综合场景的 STATE_TRACE 多为运行身份和非空检查。上述检查没有统一要求每条冻结断言指向支撑其内容的已验证事实。 [断言读取](../../../../scripts/acceptance/stage6_gate.py#L325) · [命令事实约束](../../../../scripts/acceptance/stage6_gate.py#L635) · [逐检查匹配](../../../../scripts/acceptance/stage6_gate.py#L671) |

### 本轮原样复现

从 `7e886460` 的独立评审检出驱动本轮复现，脚本分别从两次失败候选读取受保护工具的 Git blob。实际命令见下，工具路径按本机替换。 `all` 顺序执行 `first`、`positive`、`repaired`、`browser`、`regression`。`repaired` 复用本轮前两项的真实输出。

```powershell
python -B docs/development/review/stage-06-gate/reproduce.py --case all `
  --output "<本轮独立证据目录>" --java "<java.exe>" --node "<node.exe>" `
  --chrome "<chrome.exe>" --sqlite-jar "<sqlite-jdbc-3.53.4.0.jar>"
```

本轮复现脚本退出 `0`。执行环境为 Python 3.12.7、Node v24.22.1、Chrome 158.0.8127.38、JDK 21 和 SQLite JDBC 3.53.4.0。表中的门禁退出码区分脚本成功复现和门禁实际判定。

| 归档用例 | 实际结果 | 本轮证据文件 |
| --- | --- | --- |
| `first` | 第一候选 `52b55444f9ae9874614b3f9d710200a2c764b85b` 对五个原样反例均接受，分别为总体失败与明细全通过冲突、浏览器缺后端 HTTP/SSE、JVM 缺故障与恢复对账、普通服务冒充真实 LLM、普通服务冒充真实 MCP。 | `old-replay/evidence-control-results.json`、`old-replay/conditional-mock-results.json` |
| `positive` | 第二候选在真实 Chrome/JVM 采集后，完整隔离样例 CLI 退出 `0`。状态 `PASSED`，核验 4 个检查、3 个实测命令、23 个证据文件。`executionMode=infrastructure`，`nextStageAllowed=false`。 | `cli-verified/cli-positive.json`、`cli-verified/infrastructure-sample-report.json` |
| `repaired` | 第二候选拒绝首轮五个反例及其余四个对照。九项退出码依归档顺序为 `1, 2, 1, 1, 1, 2, 1, 2, 2`。 | `repaired-original-controls.json` |
| `browser` | 浏览器实际导航 1 次、观察到 1 对 HTTP/SSE，报告声明 2 个独立场景。第二候选的完整 CLI 错误退出 `0`。 | `boundary-two-cases.json`、`boundary-cli/cli-positive.json` |
| `regression` | 无受管 runtime 的正常状态对照获接受。非 JSON 占位反例预期拒绝，实际也获接受。此项是归档的命令核验对照。 | `regression-trace-boundary.json` |

本机原始执行记录保存在隔离目录 `backend/target/stage06-gate-redesign-replay/`，日志在同级 `stage06-gate-redesign-replay.log`。目录内 `verification-summary.json` 索引了本轮关键原始输出及其 SHA-256，摘要文件的 SHA-256 为 `3b52cc8d4b270322fd31b7f58eab3745783b0cb2284c76193807241167ac533b`。本方案在版本库内保存本轮结果摘要，可按固定归档重新生成原始证据。本轮执行限于上述归档复现，完整测试矩阵列为后续实施验证。

## 2. 拟调整的证据验证架构

```mermaid
flowchart TD
    I["冻结检查、命令及有限证据契约"] --> A["1. 实际执行验证"]
    C["capture 记录步骤、原始产物及独立观测"] --> A
    A -->|"已核验执行和索引资产"| B["2. 类型化内容验证"]
    I --> B
    B -->|"已验证的事实、执行边界和来源"| D["3. 冻结断言匹配"]
    E["Reviewer 的断言及原始证据引用"] --> D
    I --> D
    D --> F["逐检查结果和 Stage Gate 总体判定"]
```

1. **实际执行。** 复用 `verify_command_record` 的执行与来源核验，匹配候选、实际源 SHA、轮次、会话、`runId`、目标、命令、夹具及产物。若有受管服务，再核对独立采集的进程与服务身份、步骤时序、数据库和构建。执行成功只允许继续核验类型化证据。
2. **证据内容。** 在执行与资产核验完成后，按冻结的必需证据类型调用集中校验入口。类型分派在 runtime 条件之外。runtime 提供额外对账上下文。每个处理器返回有限的已验证事实及可追溯来源，或给出缺失/冲突诊断。命令元数据、日志和 JUnit 沿用现有专用检查。截图继续核对 PNG 及与场景报告的绑定，用于辅助定位，实际业务断言由对应观测支持。比较证据保留历史工具的专用解析。条件批准证据继续按适用条件核对。
3. **断言匹配。** `verify_commands` 按冻结要求核验 Reviewer 引用的具体断言及其支持事实。以执行、场景或阶段、类型及原始观测为键。内容不满足冻结条件时给出实际失败，欠缺证据时阻止准入。Reviewer 保留对业务预期、夹具可信度、计划覆盖以及开放缺陷的独立审查职责。

整个调整沿用单机采集、Git 信任锚和现有 CLI。门禁读取已批准的有限观测和预期比较，业务测试继续由冻结夹具执行。

## 3. 冻结契约及采集记录

拟保留外层清单和结果的现有 `schemaVersion`，在 `execution.evidenceContractVersion` 记录受保护的类型契约版本。以下为拟议字段，均随清单批准冻结。

| 位置 | 字段与约束 |
| --- | --- |
| 冻结检查 | 延用 `checks[].verificationIds` 和 `checks[].assertions[verificationId]` 指定检查需要的断言 ID。相同断言可以被多个检查引用。 |
| 冻结验证定义 | `capture.proof` 声明所用受支持的 `browser`、`state`、`recovery` 或 `protocol` 契约及断言的匹配规格。`capture.proof.assertions[assertionId]` 给出有限的规则类型、预期场景/阶段、需要的原始观测角色和预期字段。测试所允许的 JUnit 套件/用例仍在 `capture.suites`，需要关联时由断言规格指向确切 suite/case。 |
| 采集元数据 | 沿用命令身份、steps、reports、optional runtime。拟新增 `observations[]`，既可来自受管 runtime，也可从获批的独立回归夹具采集。每项记录有 `observationId`、类型、实际 step/场景执行或恢复阶段、采集者、顺序/时点、源和资产路径/摘要。命令范围内观测 ID 唯一。 |
| 浏览器执行记录 | 在采集器所有的观察通道中补记场景槽、`executionRef`、浏览器 target/frame/loader、真实导航或已登记操作、开始和结束边界，以及该窗口独立采样的 HTTP/SSE/DOM/后端状态。 |
| 需要内容对账的报告 | 按类型注明契约版本和来源执行。报告行可以引用 `observationId` 并携带测试主张。以采集记载为事实来源，报告字段等于获批观察投影才可使用。 |
| 断言报告 | 保留 `id,status` 并为要求证据的断言提交对应 `observationRefs` 或明确的 JUnit case 引用。Gate 生成内部已验证匹配关系，记录覆盖了哪些冻结要求值及源资产 ID。 |

新类型字段和规则均进入冻结草案与正式清单的现有一致性检查。路径和哈希沿用资产索引，身份沿用采集记录，避免在每个消费层重新定义候选概念。配置含不受支持的类型、可共享范围或匹配规则时，按冻结输入问题拒绝。缺失必需观测/报告返回 BLOCKED。格式非法、来源矛盾或实际比较失败返回 FAILED。既有阶段的退出码语义沿用原门禁。

## 4. 浏览器独立场景与共享匹配

将目前的场景字符串集合升级为冻结的场景规格列表，并为场景指定执行策略。示例仅表示结构，场景 ID、端点及预期由实际批准的夹具定义。

```text
scenario A     distinct, freshness: navigation + new SSE subscription
scenario B     distinct, freshness: navigation + new SSE subscription
scenario C     reuse A,  required: the same HTTP result and DOM fields
check X        assertion x on scenario A
check Y        assertion y on scenario A
```

- **边界由采集器确认。** 受保护采集器按冻结顺序开启独立场景槽。夹具可以请求开始测试动作、报告用例结果。对于要求重新导航的槽，CDP 必须确认实际主 frame 导航或加载发生，记录新的 loader/导航标识及序号。受管 observer 可复用同一个浏览器进程或 CDP 目标。导航也可由受保护的隔离执行器按冻结目标发起。需要同页面独立触发时，只使用可独立观察且已登记的操作及其确认事件。未取得这类实测边界的场景返回 BLOCKED。
- **观测归属。** HTTP 请求和 SSE 订阅根据 CDP 的 target/frame/loader 与请求开始顺序归到对应边界。窗口从采集器发起导航或开启操作槽起记录，允许接纳早于 `Page.frameNavigated` 的同 loader 导航请求。严格使用冻结的地址、方法、状态和 SSE 类型。要求新订阅时，必须看到边界内的新连接及由该连接实际收到的事件。测试是否要求不同事件 ID 或实体版本，由冻结预期决定。DOM 和后端独立采样在该边界内完成。采用顺序窗口避免旧页面的异步消息混入新场景，捕获到的延迟/不明确归属不能支持独立场景。
- **独立与共享。** distinct 槽须指向各自的独立实测边界，旧槽的 HTTP/SSE 不能通过复制 ID、时间戳或报告行服务新槽。reuse 只允许使用明确指定的、已验证实测场景，原始观察还需满足该断言自身字段和状态条件。声明需要 fresh 导航、订阅或操作的场景不得配置 reuse。多个检查引用同一个充分的场景或事实，保留相同资产引用即可。
- **实际观察的导出。** 优先复用现有独立 CDP 观察脚本和进程。观察结果由受保护采集器写入其原始记录或通过独立通道收集，夹具报告继续保存在现有报告输出。Gate 根据冻结契约和原始记录重建归属，夹具提交的 `executionRef`、场景 ID 和 `PASSED` 标签都不独立产生执行事实。该方案沿用本地可信采集与夹具 SHA 审查的信任边界。

这样对应第二轮反例的两个独立场景只有一个已确认边界。即使 HTTP/SSE 和 DOM 内容原本有效、资产全部重新哈希，第二个场景仍缺少它要求的新导航和订阅。允许共享的对照继续通过同一对观察。

## 5. 有限 STATE_TRACE 契约

在现有 `STATE_TRACE` 证据类别内增加受保护的内容 profile。声明 `STATE_TRACE` 的命令须注册一个状态 profile，JVM 可在 `state` 中指向现有 `recovery` 内容。`DEVICE-E2E` 同时注册并验证 `browser` 和 `state`。各 profile 都验证版本、候选及实际源、执行身份、类型与字段、原始观测引用和声明值的匹配，再执行其固定的比较。

| profile | 必需事实及匹配 |
| --- | --- |
| `jvm-recovery` | 重用 `before/fault/after` 与恢复后的快照、实际注入故障位置、不同 JVM 和同一数据库对账。按冻结要求核对回滚前后保留字段、预期阶段和收据集合，排除遗漏、重复或回滚生效前的不合格状态。恢复和故障观测可分别支持多个同恢复执行的断言。 |
| `regression-state` | 允许无受管 runtime，但必须有按冻结夹具与 command step 实得的状态、事件、收据或查询观察。使用已登记的独立夹具测量点输出或已批准的只读快照采集，采集器保留原始记录和来源摘要。在独立 fixture 产生 JUnit 的情形对齐确切 suite/case，状态报告必须引用测量结果。按冻结业务预期核对有限的字段投影、收据集合、查询结果或需要的前后值。E2E-K 等业务回归使用原检查需要的实际结果。 |
| `device-e2e-state` | 对照独立采集的后端快照和夹具指定的事件/收据记录，绑定到现有综合场景的基线阶段和操作后阶段。将冻结的关键字段、事件引用和前后一致性用于对应断言。与同一执行的浏览器观察关联，受管 runtime 的存在、报告声明和非空列表只是上下文。 |

隔离基础设施可采用 `regression-state` 内显式标记的最小收据观测。新版夹具执行真实 SQLite 内存查读并按冻结套件/用例采集返回行，验证确有指定这条收据后生成结构化证据。该最小契约限于样例模式。生产累计回归仍以相应冻结的业务状态、事件及不变量为要求。状态证据内容处理先于断言匹配，JSON 非法或占位文本进入状态类型校验后直接拒绝。

固定比较优先复用已有的状态投影相等、冻结预期字段对比、事件引用或收据集合对照。具体业务过程、谓词和独立预期仍由已有领域夹具维护。Gate 依据经核准的有限类型进行比较，不引入脚本表达式或万能状态轨迹 DSL。

## 6. 冻结断言的满足条件

匹配一个断言时，按照 `checkId → (verificationId,target) → assertionId → 场景执行/恢复阶段/用例 → 需要的原始观测` 检查完整链。检查实际输出落在哪个命令及资产，不允许尚未验证的资产或泛化 PASS 提供事实。拟定规则如下。

1. 检查所用的断言 ID 必须来自同一冻结命令和目标验证。该 ID 的实际记录可引用类型处理器输出的已验证事实。规定 JUnit case 的同时要求该 case 实际执行、通过且属于相同的命令来源。由 Reviewer 上传的文件同时引用命令和断言，只能说明该文件归属。
2. 逐项核对所需的观测角色和条件，例如 `browser_state_agrees` 对应场景的独立导航、HTTP、SSE、DOM、后端状态和冻结字段，`recovery_state_preserved` 对应故障及相邻快照和恢复收据，`regression_observed_result` 对应真实回归观察，`live_operation_outcome` 对应批准端点、确切协议操作及结果。实现应采用一致的规则名称，此处名称为设计示意。
3. Reviewer 的检查资产引用必须包含对应的断言报告，并能解析到所支持事实的源资产。一个源资产可含若干测量点或支撑多个检查，只有同一语义满足相应冻结条件时才复用。报告中重复定义同一断言、缺失/歧义观测、引到别的命令/候选/阶段或未经许可借用独立场景时拒绝。
4. 静态和历史兼容 profile 保留对应的既有专用检查。无适用断言的 profile 仍经过其必验内容核验，要求的类型内容校验不会因 `ASSERTIONS` 缺席而退回仅校验文件引用。

| 横向检查 | 调整范围 |
| --- | --- |
| DEVICE-E2E | 同时应用浏览器场景和综合状态 profile。对状态断言要求指定前后快照、事件/收据和同执行归属。已有场景业务语义及冻结最低证据由原验收计划约束。 |
| JVM | 保留双进程、同库、故障、恢复与一致性规则。把现有整体通过结果映射到对应阶段的断言所需事实。 |
| 真实 LLM/MCP | 保留每个条件的独立审批、provider 配置摘要、实际代理交易、协议格式及批准操作。断言须引用与冻结操作和预期结果相关的具体当次交易。一个真实交易可支撑多个读取该结果的断言。不同条件之间不借用交易。 |
| 累计回归 | 无 runtime 路径也执行类型内容校验。保留 JUnit/用例核验，把状态或查询输出与具体冻结断言对账。 |

## 7. 计划修改范围

| 文件 | 拟变更及沿用 |
| --- | --- |
| `stage6_gate.py` | 把实际执行核验、类型分派和逐断言匹配分开。保留候选、受保护 Git blob、冻结、资产索引和前置校验。原 `verify_runtime_reports` 的检查缩为可选运行对账或并入对应类型处理器，统一证据入口始终执行。 |
| `stage6_evidence.py`、`stage6_verifications.json` | 复用浏览器、JVM 和协议校验，增加有限的状态 profile、场景边界与断言匹配。由受保护注册定义各 Stage6 profile 的必需类型和校验规则。遗留 profile 保留现有命令和证据约束。 |
| `capture_stage6.py`、`stage6_browser_observe.mjs` | 复用隔离 checkout、文件摘要、捕获步骤和独立 CDP 观察。增加场景窗口、实际导航/操作记录、每窗口 DOM/后端采样，以及批准的非 runtime 测量点采集。协议代理 `stage6_observe.py` 沿用现有观测并暴露必要的已记录交易关联。 |
| `stage_gate.py` | 沿用 CLI、历史分支、索引和总体判定。若需传入版本或增加诊断，只涉及阶段6入口。 |
| 现有 `test_stage6_*.py`、`stage6_infra_smoke.py` 与独立对照 | 先在现有测试结构补矩阵和等价新版夹具，再实现。保持原 37 项及现有 62 项组合中的断言。隔离样例生成版本化冻结和证据，并实际通过 CLI。原归档夹具继续以原候选重现。 |

## 8. 专项测试矩阵及完成条件

此矩阵在实现批准后先作为新增测试。正反向对照须保持真实命令运行，并在内容反例重算外部索引摘要，避免仅测试哈希或版本错误。

| 组别 | 正向 | 反向及预期 |
| --- | --- | --- |
| 独立浏览器场景 | 同一 Chrome 实际执行两次独立导航，分别有合格 HTTP、新 SSE 订阅和 DOM/后端快照。 | 冻结两个独立场景而只做一次导航。复制场景 ID 或执行 ID、旧窗口 HTTP/SSE、事件归属到其他 frame。存在真实内容但第二个执行未观察到时拒绝。 |
| 共享规则 | 两个检查共享同一合格场景及事实。明示 reuse 的场景同时满足各自的冻结条件。 | 未声明共享、为 fresh 槽引用 reuse、共享中仅满足一条断言。重复报告或未知 ID 使匹配歧义时拒绝。 |
| 浏览器内容 | 每个场景的 HTTP/SSE、DOM 和后端状态均来自该窗口且对账。 | 有新导航而缺 SSE，收到上一订阅的迟到事件，采集器状态和报告状态冲突。依缺失或矛盾给出 BLOCKED/FAILED。 |
| 累计回归无 runtime | 用真实夹具执行测试，核对 JUnit 报告、结构化状态和断言均与实际测量一致，处理器无需受管服务。 | 非 JSON 占位、空 JSON、错 profile、PASS 文本、声明和实际收据/查询不符、证据来源错误、证据有内容但不支持冻结断言。 |
| JVM 与综合状态 | 故障、前后状态及双 JVM 恢复可对账。综合场景的前后测量及业务事件归于同一冻结执行。 | 缺故障、把快照配到错误阶段、同库身份错、丢失/重复收据、综合状态为占位或引用另一场景的状态。 |
| 执行身份和断言相关性 | 同运行的具体事实满足正确的检查、命令、目标和用例。 | 旧候选、其他轮次、run 或 target、只交叉引用同命令的无关文件、已通过的不同 JUnit case、角色或状态不符。匹配须拒绝。 |
| 真实服务条件 | 启用及配置各自获批。用独立环回夹具对照合法协议格式与指定操作，对获批的真实私有端点以实测核对相应断言。 | 以普通 HTTP 响应冒充协议，以观察到的其他工具交易支撑指定断言，把一次 LLM 实测替代 MCP 条件，或提供未批准适用状态。 |
| 旧结果保持及完整 CLI | 首轮五反例在原候选仍可复现，在第二轮候选仍按记录拒绝。第二轮两个原样反例在失败候选仍可复现。新版合法冻结从真实 Chrome/JVM、采集、独立引用到真实 CLI 退出 0，`executionMode=infrastructure`、`nextStageAllowed=false`。 | 两轮七个反例的等价新版输入分别在原缺陷相关的内容或总体核验处拒绝。保留原 CLI 反向对照，复查总体结论冲突、Git blob 改动、样例输入用于正式入口、掉项和错误的隐式版本降级。 |

完整隔离 CLI 首先保留原 4 检查、3 实测命令的覆盖，以新版结构生成相同生命周期的正例。额外执行含两次实测和允许共享的浏览器对照，并在命令内容核验入口验证无 runtime 及综合状态。基础设施样例、原样复现和生产阶段的实际冻结输入隔离保存。生产 151 个最低 ID 的历史和阶段6覆盖测试、现有历史门禁和 62 项组合均须通过。

## 9. 兼容、版本及回滚

- 阶段1～5沿用历史实现、已发布报告及原指南字节。阶段6沿用累计最低覆盖、`nextStageAllowed` 判定和独立条件批准。新版本只进入批准并冻结的阶段6契约。继续校验精确 Git blob 摘要、审批日期与候选登记。总体结论不一致的报告保留现行拒绝行为。
- 拟以 `evidenceContractVersion=2` 标识新版证据约束，命令注册、采集、类型验证和样例作为受保护版本一起发布。正式阶段6需要显式选用获批版本，版本未知或与已保护注册不符时拒绝。历史原样夹具用原批准的 Git 版本复跑。
- 新旧等价对照以实际观察和预期为准。浏览器反例在 v2 重做一次真实导航，保持两个独立场景指向同一观测的语义。预期在边界校验处被拒绝。占位反例保持真实 JUnit/断言执行及原始非 JSON 内容，外部身份、索引、命令和版本均合法，预期在必需状态内容解析处拒绝。另测合法 JSON 但无实测内容的变体。缺版本字段或改哈希的拒绝作为单独用例。
- 范围限于获批的门禁、证据采集、独立测试夹具和受保护规格。暂缓阶段6正式冻结、基线登记和业务开发。实现后提交独立基础设施候选及证据，交独立 Reviewer 按归档、等价用例和正向样例复核。
- 若变更导致阶段1～5回放差异、旧的拒绝控制退化或隔离 CLI 正例失败，停止使用新基础设施候选，整组回退代码、采集器和注册到原固定版本。保存所有已执行记录和批准。第二次失败候选继续仅用于复现和对照。恢复准入须依新的独立验证结论及负责人批准。

## 10. 版本记录及批准补充

| 版本 | 记录 |
| --- | --- |
| 1.0 | 原提交 `acb0ea43e43f95b1f3ae1ae4a8374fe52625f052`，Git blob SHA-256 为 `df5255866ea6b026c5cb27395c79cb5b2b8a55fb3ac81ce88d01ee3cedcbf35c`。 |
| 1.1 | 在原文后登记项目负责人批准的四项补充要求。[批准记录](evidence-validation-redesign-approval.json) |

1. 状态观测来源为实际测量。获批的独立夹具必须绑定源码摘要、命令和用例，原始测量与测试声明独立保存并对账。验证实际状态、测量记录、断言报告和状态轨迹不一致的反例。
2. 受保护注册规格规定每种 profile 的证据类别、适用模式和最低内容。简单收据只用于明确批准的隔离样例。正式回归需要相应的业务状态、事件、查询或业务收据，完整目标/历史分支的覆盖仍由 Reviewer 核对。
3. 保留原隔离 CLI 正向链路，补测真实独立场景和合法共享，以及单次导航冒充两个场景、状态反例与综合场景双类型校验。基础设施正例退出 0 并保留 `executionMode=infrastructure` 和 `nextStageAllowed=false`。
4. 使用 `evidenceContractVersion=2`。正式阶段6拒绝缺失、降级、未知版本或受保护文件变化。阶段1～5及两轮原始独立夹具通过原版本回放。
