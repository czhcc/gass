# 第六阶段 Stage Gate 基础设施收尾总结

第三次独立验证通过，可信基础设施候选为 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc`。项目负责人批准其纳入第六阶段正式开发基线。支撑正式开工的基线登记、清单审批和冻结仍各循既定流程。 [第三轮验证报告](gate-verification-03/review.md)

## 建设目标与独立验证

在第五阶段正式准入和 V3.0 指南的基础上，扩展 Stage Gate 的阶段6入口、前五阶段累计覆盖、验证命令与实际证据绑定、真实浏览器和双 JVM 同库恢复，以及 LLM 和 MCP 条件项的独立审批。独立验收依据固定版本复核，历史阶段按原冻结指南、清单和证据回放。 [原适配方案](gate-adaptation-plan.md) · [原批准](gate-adaptation-approval.json) · [专项方案](evidence-validation-redesign.md) · [专项批准](evidence-validation-redesign-approval.json)

| 独立轮次 | 候选与结论 | 缺陷演变 |
| --- | --- | --- |
| 1 | `52b55444f9ae9874614b3f9d710200a2c764b85b`，FAILED | 五个原始反例错误通过，完整 CLI 正向链路待证。记录证据充分性、总体结论和准确导出工具字节三项问题。 [报告](gate-adaptation-verification.md) · [索引](gate-adaptation-evidence-index.json) |
| 2 | `e76a4f2a25e6d256308fbdaecd0162fe75872fd9`，FAILED | 修复首轮五个反例，真实隔离 CLI 正向链路通过，002、003 关闭。新增单次浏览器执行跨场景复用和无 runtime 状态占位两个反例，001 保持开放。 [报告](gate-verification-02/review.md) · [索引](gate-verification-02/evidence-index.json) |
| 3 | `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc`，PASSED | 七个原样反例在旧候选复现，v2 等价输入在相应内容或结论处拒绝。独立浏览器、合法共享及完整真实 CLI 正例通过，001 关闭，002、003 无回归。 [报告](gate-verification-03/review.md) · [索引](gate-verification-03/evidence-index.json) |

| 缺陷 | 根因与关闭依据 |
| --- | --- |
| S6-GATE-INFRA-001，MAJOR | 首轮接受非空轨迹、文件摘要和运行自声明，缺实际内容约束。第二轮已有类型对账，但按整条命令采集浏览器、按场景判定，并在 `runtime=None` 时绕开状态内容。v2 使用实测场景边界与独立类型化入口，要求冻结断言可追溯到具体事实。第三轮用七个原反例、v2 对照和对应正例复核。 |
| S6-GATE-INFRA-002，MAJOR | 原阶段6入口缺总体 JSON 状态与 Markdown、逐项结果的约束。总体冲突、失败、阻塞、缺失和开放重大缺陷均按批准规则拒绝。第二轮关闭，第三轮保持。 |
| S6-GATE-INFRA-003，MINOR | Windows 上原导出操作将工作区换行带入受保护文件，造成批准 Git blob 摘要对不上。独立导出逐文件按二进制取得 Git blob，和信任提交、候选、基线与执行字节逐项比对。第二轮关闭，第三轮保持。 |

两轮修复记录原样保留。 [第一次修复](repair-01/report.md) · [第二次专项修复](repair-02/report.md)

## 三层验证与证据契约

1. **实际执行。** 候选及前置阶段、独立信任 SHA、冻结清单、命令、用例、构建、实际进程、服务地址、隔离数据库和 Reviewer 会话在执行记录中绑定。
2. **类型化证据。** 受保护注册定义各检查的最低类别及适用范围。校验浏览器 HTTP/SSE/DOM、JVM 故障与恢复、累计回归和设备综合状态，以及获批协议交易。受管 runtime 提供实际服务上下文，无 runtime 的专用状态证据也进入内容分派。
3. **断言匹配。** 连接检查、验证命令、实际场景或阶段、断言和原始观测。Reviewer 的引用同时支持断言记录和已验证的事实。业务语义、夹具覆盖、批准范围及未解决缺陷始终由独立 Reviewer 判断。自动校验的范围限于已批准的信任边界和已定义的证据异常。任意证据造假的识别超出该范围。

阶段6采用精确的整数 `evidenceContractVersion=2`，版本缺失、降级、未知或格式不符均拒绝。浏览器以 CDP 主 frame 导航、loader、请求及订阅顺序建立独立窗口，并在该窗口记录 DOM 与后端状态。不同 `distinct` 场景各需一个实测边界。冻结的 `reuse` 可以共享先前场景的充分证据，多个检查可引用同一已验证观测。现行契约支持独立导航，新增同文档内独立操作时需定义可独立采集的事件和相应批准契约。

`STATE_TRACE` 必须和本次执行的实际结果对账。JVM 核对真实故障、双进程、同一隔离库、前后快照和业务收据。DEVICE-E2E 同时核验浏览器和设备前后状态。无 runtime 的累计回归将受保护采集日志中的实际测量，与获批夹具、JUnit 套件和用例、轨迹及冻结断言关联。简单 SQLite 收据为隔离样例规格，正式回归要求对应的业务状态、事件、收据或查询，适用累计检查继续保留。

## 可信版本、隔离及历史兼容

以通过的 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc` 为独立信任起点，按 Git blob SHA-256 保护下列 13 个文件。第三轮的独立导出、开发测试登记及本次原样比对一致。 [逐文件摘要](../../review/stage-06-gate/closeout/archive-index.json)

- 入口与验证实现为 `stage_gate.py`、`stage6_gate.py`、`stage6_evidence.py`。
- 注册与采集为 `stage6_verifications.json`、`capture_stage6.py`、`stage6_browser_observe.mjs`、`stage6_observe.py`。
- 测试与隔离样例为 `test_stage_gate.py`、`test_stage6_gate.py`、`test_stage6_capture.py`、`test_stage6_evidence.py`、`test_stage6_redesign.py`、`stage6_infra_smoke.py`。

正式入口继续核对五个前置准入和 151 项最低覆盖。隔离样例使用独立仓库、候选、标记、输出和批准模式，正向只证明基础设施，`nextStageAllowed=false`。S6-C01 和 S6-C02 的正式联调按各自批准配置和真实执行确认，第三轮协议试验使用隔离环回。历史阶段1～5采用各自的候选、冻结输入和证据。第三轮实际重放 11 份原门禁，并与当前历史入口对照一致。维护若涉及验证通过条件、证据要求、注册规格或保护文件，应取得批准并提交重新验证依据。

## 验证结果与材料

第三轮独立验证的真实 Chrome/JVM CLI 正例退出 0，通过 7 项检查、5 条命令并核验 40 份证据。后端 175 项、前端 86 项、门禁 70 项及构建、格式、架构检查均通过。收尾归档保留三轮报告和索引，前两轮 71 份、第三轮 91 份关键原始证据或路径脱敏副本，包含第三轮独立 CLI 的全部 40 个索引资产。全部 1,562 份索引内原始证据在收尾时逐份核验。

基础设施合并提交为 `35c099363dd31bb5da3d1b46c3e1128c4404df02`。核对业务代码、测试和配置与通过候选一致，13 个受保护 Git blob 的 SHA-256 全部匹配。合并后的后端 175 项、前端 86 项、门禁 70 项、Spotless、生产构建及架构检查通过。五份历史通过记录重放一致，逐项移除 151 个最低覆盖检查均按预期拒绝。使用从合并提交精确导出的工具运行真实隔离 CLI，正例退出 0，27 个反向对照均拒绝。

单次导航反例首次运行在 Chrome 采集启动时读取 `target.json` 触发一次 `JSONDecodeError`。使用同一批受保护工具独立重跑后，实际 CLI 退出 2，诊断为缺少第二个执行边界。此处保留启动时序问题供后续维护。Vite 构建仍提示 Comparison 分块超过 500 kB。 [集成结果与原始证据摘要](../../review/stage-06-gate/closeout/integration-results.json)

[收尾归档及重放命令](../../review/stage-06-gate/closeout/README.md) · [最终证据索引](../../review/stage-06-gate/closeout/archive-index.json)
