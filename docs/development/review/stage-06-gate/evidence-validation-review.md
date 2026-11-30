# 第六阶段 Stage Gate 证据验证架构评审

以下源码位置以第二次失败候选 `e76a4f2a25e6d256308fbdaecd0162fe75872fd9` 为基准。首轮源码位置标明候选 `52b55444f9ae9874614b3f9d710200a2c764b85b`。当前缺陷状态遵循两轮独立验证记录。[首轮](../../acceptance/stage-06/gate-adaptation-verification.md) · [第二轮](../../acceptance/stage-06/gate-verification-02/review.md)

## 冻结输入、取证与核验调用链

```mermaid
flowchart TD
    A["批准草案、冻结清单及候选登记"] --> B["check ID → verificationIds 与 assertions"]
    B --> C["命令注册、目标 checkout 与取证合同"]
    C --> D["capture_stage6.execute 执行并落盘"]
    D --> E["capture.json、日志、JUnit、状态或协议轨迹"]
    E --> F["evidence-index 路径、哈希和候选来源"]
    F --> G["verify_command_record 核验采集与内容"]
    B --> H["verify_commands 逐检查核对证据及断言"]
    G --> H
    H --> I["CLI 报告、退出码及准入字段"]
```

| 层次 | 实际关联与入口 |
| --- | --- |
| 冻结输入 | `check-manifest.json` 的批准草案摘要、基线、V3.0 指南字节、条件、检查集合、验证规格和独立候选登记。阶段 6 使用独立导出的受保护工具和外部信任 SHA，逐个比对批准版本、工具、基线与候选的 Git blob。生产覆盖合并五阶段历史要求与阶段 6 新增要求，独立对照核验了 151 个最低覆盖 ID。[stage_gate.verify_manifest](../../../../scripts/acceptance/stage_gate.py#L201) · [stage6_gate.verify_infrastructure](../../../../scripts/acceptance/stage6_gate.py#L42) · [validate_frozen](../../../../scripts/acceptance/stage6_gate.py#L233) |
| 命令和条件注册 | 检查以 `verificationIds` 引用命令。每个验证定义含 `target`、`capture.argv`、相对 `cwd`、夹具 SHA、输出类型和可选 JUnit 套件或 `runtime`。`capture.proof` 定义浏览器、恢复或真实协议约束。冻结 `checks[].assertions[verificationId]` 中的用例 ID，浏览器要求该集合等于冻结场景集合。真实 LLM/MCP 各有条件，启用时审批的服务配置与冻结协议契约一致。[注册规格](../../../../scripts/acceptance/stage6_verifications.json) · [verify_definition](../../../../scripts/acceptance/stage6_gate.py#L138) · [条件、场景校验](../../../../scripts/acceptance/stage6_gate.py#L290) |
| 实际命令和独立观察 | 采集器核对独立 checkout SHA 和夹具，按 argv 执行，在新输出目录保存日志和退出码。受管构建记产物摘要，服务记录地址、PID、探测与生命周期。浏览器辅助采集运行于受保护的 CDP 目标，申请启动由独立采集器控制。恢复由独立采集器发起故障请求。真实协议经采集代理。[capture_stage6.execute](../../../../scripts/acceptance/capture_stage6.py#L319) · [runtime_steps](../../../../scripts/acceptance/capture_stage6.py#L239) · [CDP 观察](../../../../scripts/acceptance/stage6_browser_observe.mjs#L17) · [协议代理](../../../../scripts/acceptance/stage6_observe.py#L69) |
| 索引和逐检查引用 | `verify_index` 对每件资产核查根目录、路径唯一性、候选/来源和 SHA-256。评审表行的 `evidenceRefs` 必须转到关联该检查 ID 的资产。已有阶段分支保留原核验规则。[stage_gate.verify_index](../../../../scripts/acceptance/stage_gate.py#L281) · [verify_review](../../../../scripts/acceptance/stage_gate.py#L328) |
| 命令与报告核验 | `match_commands` 要求每个适用的 `(verificationId,target)` 对应实际命令。命令引用唯一采集记录，采集身份匹配候选、运行、会话、轮次与冻结参数。`verify_command_record` 对准备好的日志、实际可执行参数、JUnit 和结构化断言逐项核对，并调用 `verify_runtime_reports`。最后 `verify_commands` 检查必需证据类型，并将冻结的检查、命令及用例绑定到相交的资产引用。[match_commands](../../../../scripts/acceptance/stage_gate.py#L386) · [verify_command_record](../../../../scripts/acceptance/stage6_gate.py#L565) · [verify_commands](../../../../scripts/acceptance/stage6_gate.py#L648) |
| 结果发布 | `evaluate` 核对冻结、索引、独立评审及历史前置结论后执行命令核验。CLI 从候选外的工具目录运行，以独占方式发布报告。阶段6要求 JSON/Markdown 总体一致且明确通过，样例入口成功退出 0 时准入字段仍为 false。[stage_gate.evaluate](../../../../scripts/acceptance/stage_gate.py#L612) · [CLI](../../../../scripts/acceptance/stage_gate.py#L655) · [verify_overall](../../../../scripts/acceptance/stage6_evidence.py#L11) |

## 当前证据结构及核验范围

### 浏览器

- `capture.runtime.cycles[]` 记录独立观察 `observed.browserNetwork`、`browserDOM`、`browserState`，以及 `services` 与构建摘要。CDP 辅助端读取真实 `Network.responseReceived`、EventSource 消息和选定 DOM 字段。[capture_stage6.browser_observer](../../../../scripts/acceptance/capture_stage6.py#L214) · [观察实现](../../../../scripts/acceptance/stage6_browser_observe.mjs#L40)
- `HTTP_SSE_TRACE` 的 HTTP 行含请求 ID、方法、地址、状态与 body。SSE 行含 ID、请求 ID、事件 ID、类型与 data。`BROWSER_TRACE` 的场景记录含 `id`、`httpRef`、`sseRef` 和 `rendered`，轨迹绑定浏览器版本及 PNG 摘要。两种报告都绑定 `runId`、`sourceCommit`、cycle 与实际服务身份。[实际网络](evidence/round-02/cli-verified/stage6-browser/cycle-1/devtools/network.json) · [独立 DOM](evidence/round-02/cli-verified/stage6-browser/cycle-1/devtools/rendered.json) · [场景报告](evidence/round-02/cli-verified/stage6-browser/cycle-1/browser.json) · [原始截图](evidence/round-02/cli-verified/stage6-browser/cycle-1/screen.png)
- 门禁要求报告网络记录来自独立 CDP 观察，并比较 HTTP、SSE、场景渲染、独立 DOM 与后端状态的指定字段。场景内引用及内容核验已实现。场景 ID 与一次独立执行、导航或观测窗口之间的关联尚未核验。当前循环也未按场景要求验证引用独占或可共享的范围。[verify_runtime_reports](../../../../scripts/acceptance/stage6_gate.py#L470) · [check_browser](../../../../scripts/acceptance/stage6_evidence.py#L89)

### JVM 恢复及 STATE_TRACE

- 受管 JVM 恢复固定两个运行周期。采集记录不同 PID、启动退出、`databaseBefore/databaseAfter` 的路径/设备/inode，以及独立 `before/fault/after` 观测。恢复的 `STATE_TRACE` 为带运行、来源、周期、服务与数据库身份的 JSON，`observations[]` 装入前后状态以及首周期的故障状态码与位置。核验对比独立快照、事务回滚、数据库身份和预期收据顺序无关集合，拒绝遗漏或重复。[verify_runtime](../../../../scripts/acceptance/stage6_gate.py#L367) · [恢复核验](../../../../scripts/acceptance/stage6_gate.py#L484) · [check_recovery](../../../../scripts/acceptance/stage6_evidence.py#L116) · [首周期状态](evidence/round-02/cli-verified/stage6-jvm-recovery/cycle-1/state.json) · [重启后状态](evidence/round-02/cli-verified/stage6-jvm-recovery/cycle-2/state.json)
- `STAGE6-REGRESSION-PROOF` 需要 `TEST_REPORT`、`ASSERTIONS` 和 `STATE_TRACE`，注册没有受管 runtime。累计夹具正例的状态证据包含 `runId`、`sourceCommit` 和实际收据观测。当前该类型在非 runtime 分支没有状态内容解析或收据到具体断言的语义关联，只核验文件及类别存在和独立 JUnit/断言内容。[注册](../../../../scripts/acceptance/stage6_verifications.json#L145) · [早返回](../../../../scripts/acceptance/stage6_gate.py#L434) · [内容调用](../../../../scripts/acceptance/stage6_gate.py#L634) · [类别检查](../../../../scripts/acceptance/stage6_gate.py#L666)

### 真实 LLM 和 MCP

- 启用的冻结条件绑定审批服务配置 `mode`、`providerId`、具体端点、协议和允许操作。模型契约还绑定请求及可选响应模型名称。采集代理定向转发并保存 `transactions[]` 的交易 ID、配置和请求/响应摘要、HTTP 结果及脱敏的协议结构。地址可为合法私有化部署，批准配置和实际协议决定可接受性。[协议结构](../../../../scripts/acceptance/stage6_evidence.py#L64) · [审批绑定](../../../../scripts/acceptance/stage6_gate.py#L290) · [代理](../../../../scripts/acceptance/stage6_observe.py#L69)
- `PROTOCOL_TRACE` 报告声明实测交易 ID，门禁与独立代理观察核对。LLM 核验 OpenAI Chat/Responses 请求及相应模型回复。MCP 核验 JSON-RPC 身份、握手及获批工具操作。报告断言通过 `transactionIds` 引用当次真实交易，当前验证没有进一步赋予每个断言单独交易所有权。两轮的协议反例使用普通本机 HTTP，协议形状正向对照使用环回夹具。[protocol_operation](../../../../scripts/acceptance/stage6_evidence.py#L139) · [check_protocol](../../../../scripts/acceptance/stage6_evidence.py#L176) · [交易核验](../../../../scripts/acceptance/stage6_gate.py#L500) · [断言引用](../../../../scripts/acceptance/stage6_gate.py#L640)

## 两轮缺陷及已验证边界

| 发现 | 实测与代码位置 |
| --- | --- |
| 首轮 `S6-GATE-INFRA-001` | 旧候选 `stage6_gate.py:385` 的 `verify_runtime_reports` 只检查非空观测、来源和服务身份。HTTP/SSE 与 JVM 轨迹占位、普通环回 HTTP 冒充真实 LLM/MCP 共四个反例被接受。第二轮内容校验拒绝四项原样内容。相关调用为旧候选 `stage6_gate.py:457` 的 `verify_command_record`。 [首轮命令证据反例](evidence/round-01/review/evidence-control-results.json) · [首轮条件反例](evidence/round-01/review/conditional-mock-results.json) · [第二轮重验](evidence/round-02/review/repaired-original-controls.json) |
| 首轮 `S6-GATE-INFRA-002` | 旧候选 `stage_gate.py:328` 的 `verify_review` 不比较总体状态。整体 FAILED 与全绿明细被接受。第二轮通过总体一致性及其追加拒绝对照，缺陷已关闭。[第二轮 verify_review](../../../../scripts/acceptance/stage_gate.py#L328) · [总体核验](../../../../scripts/acceptance/stage6_evidence.py#L11) |
| 首轮 `S6-GATE-INFRA-003` | Windows 下工具导出有换行字节变化。第二轮逐文件通过 `git show <sha>:<path>` 的字节导出，重新匹配受保护文件摘要。缺陷已关闭。[Git blob 与版本链绑定](../../../../scripts/acceptance/stage6_gate.py#L31) |
| 第二轮 `S6-GATE-INFRA-001` 浏览器场景复用 | 冻结场景含 `browser-reads-managed-backend` 与 `second-navigation-fresh-sse`，后者要求独立导航获取新 SSE。一次导航的两个场景均引用 HTTP `70736.2` 与 SSE `message:70736.3:1`。两个可重用的 ID 逐个通过内容检查，实际 CLI 退出 0。冻结列表集合一致和报告内 ID 唯一不能证明执行独立。[场景循环](../../../../scripts/acceptance/stage6_evidence.py#L97) · [场景集合关联](../../../../scripts/acceptance/stage6_gate.py#L306) · [实际对照](evidence/round-02/review/boundary-two-cases.json) |
| 第二轮 `S6-GATE-INFRA-001` 累计回归状态占位 | `verify_runtime_reports` 因 `runtime=None` 直接返回空结构。`require_profile_evidence` 核对类别存在。两次运行都执行 Python unittest 的 SQLite 收据断言，由夹具写出 JUnit 格式的 XML。JUnit 和断言核验不读取状态文件，非 JSON 占位输入与实际收据状态 JSON 均被接受。E2E-K 及其他采用 `STAGE6-REGRESSION-PROOF` 的检查受此缺口影响。[早返回](../../../../scripts/acceptance/stage6_gate.py#L434) · [对照结果](evidence/round-02/review/regression-trace-boundary.json) · [占位原文件](evidence/round-02/regression-trace-boundary/placeholder/stage6-regression-proof/state.json) |

## 测试与待评审边界

- 原门禁 37 项覆盖历史阶段、候选登记、前置、命令、结果和证据文件。第六阶段增加门禁 8 项、采集 7 项及证据 9 项，连同阶段5架构检查形成 62 项组合。两条第二轮边界反例来自独立夹具，针对套件尚未验证的场景独立执行与非 runtime 状态内容。[历史测试](../../../../scripts/acceptance/test_stage_gate.py) · [阶段6门禁测试](../../../../scripts/acceptance/test_stage6_gate.py) · [采集测试](../../../../scripts/acceptance/test_stage6_capture.py) · [证据测试](../../../../scripts/acceptance/test_stage6_evidence.py)
- 专项评审需明确哪些场景要求独立执行，哪些检查允许有意共享观察。验证规格、采集来源与报表引用对每一项应能给出可复查的对应关系。
- 专项评审需检视证据内容验证是否有与运行拓扑独立的入口。状态类型在受管恢复与累计回归中的来源和结构不同，需能按注册规格复核每种类型、具体断言及缺失时的决策。
- 完整 CLI 正例验证的是隔离的四项冻结样例。真实 CLI 运行及前置校验通过，151 项生产覆盖的独立检查属于冻结结构/必需 ID 检查。作为完整生命周期的门禁执行，复现入口见 [README](README.md#复现)，原冻结材料及运行产物见 [正例归档](evidence/round-02/cli-verified/cli-positive.json)。
