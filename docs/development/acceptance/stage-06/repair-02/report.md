# 第六阶段 Stage Gate 证据验证专项修复开发报告

第二次专项修复完成，待第三次独立验证。修复依据为获批的 V1.1 方案，证据契约版本为 2。开发报告保留 `S6-GATE-INFRA-001` 的独立验证开放状态。 [方案](../evidence-validation-redesign.md) · [批准](../evidence-validation-redesign-approval.json)

## 复现和实现

专项评审归档 `7e886460b95563bab8a82645657339c8d80b12b8` 的 `reproduce.py --case all` 原样复跑。首个失败候选 `52b55444f9ae9874614b3f9d710200a2c764b85b` 重现五项错误接受，第二个失败候选 `e76a4f2a25e6d256308fbdaecd0162fe75872fd9` 已拒绝该五项，同时重现两项新反例。浏览器只能证实一次实际导航，原 Gate 接受两条场景证明。累计回归在没有受管 runtime 时绕开了状态内容核验，原 Gate 接受非 JSON 占位。先写专项测试，六项初测在缺少新版验证入口时失败，再修改实现。原两轮夹具和测试断言按归档保留。

- **实际执行。** 沿用候选、受保护工具、命令、夹具、产物、进程与隔离数据库校验。浏览器采集以 CDP 看到的主 frame 导航和独立 checkpoint 为边界，记录 loader、HTTP 请求与响应顺序、SSE 订阅与消息、DOM 以及后端前后状态。夹具通过单独的请求目录触发采样，采样结果由受保护观察器落盘。正式和隔离阶段6入口均要求精确契约版本 2。
- **内容校验。** `verify_content` 依受保护注册分派，runtime 提供实际服务上下文。浏览器每个 distinct 场景要求新的独立观察窗口。reuse 只能指向先前冻结的 distinct 场景。DEVICE-E2E 同时核验浏览器轨迹和前后状态。JVM 同库重启继续对账实际故障、回滚、恢复和收据。真实 LLM/MCP 保留实际代理采样与分别审批，并比对冻结操作和返回内容。
- **断言匹配。** 通过断言 ID 关联具体浏览器窗口、状态测量、恢复阶段或已批准协议交易。逐检查证据引用同时绑定断言报告和已验证来源。无 runtime 的回归测量从命令采集日志读取，随后按获批夹具、套件及用例与 JUnit、状态轨迹和冻结预期对账。`sample-receipt` 限于隔离样例，正式累计回归使用具有实际业务状态及事件、收据或查询的 `historical-regression`。Reviewer 继续核对业务用例与原验收标准的覆盖。

原隔离样例的浏览器实测和双 JVM 恢复流程保留，并扩充到两个独立导航、合法共享、DEVICE-E2E 双类型证据和无 runtime 的 SQLite 查询。Chrome 启动兼容参数仅用于隔离样例。批准的环境地址与业务夹具由独立 Reviewer 核对。当前支持独立导航和明确共享，后续若业务用例需要同文档内独立操作，需要为该操作提供可独立观测的事件及相应批准契约。

## 开发自测

| 已执行验证 | 结果 |
| --- | --- |
| `python -B -m unittest discover -s scripts/acceptance -p 'test_stage*.py'` | 退出 0，70 项通过，包含原 62 项。 |
| `python -B scripts/acceptance/stage6_infra_smoke.py --output <隔离目录> --java <JDK> --node <Node> --chrome <Chrome> --sqlite-jar <SQLite驱动>` | 退出 0。实际 CLI 正例 7 项检查、5 条命令、40 个证据文件，运行模式为 `infrastructure`，`nextStageAllowed=false`。同一链路另执行 26 个 CLI 拒绝对照。 |
| 同一命令使用新的隔离目录和 `--single-navigation` | 样例驱动退出 0，内层真实 Stage Gate CLI 退出 2，指出缺少第二个独立浏览器执行边界。 |
| 评审归档 `python -B docs/development/review/stage-06-gate/reproduce.py --case all` | 退出 0。两轮旧行为原样复现，旧 Chrome/JVM 正例仍退出 0。 |
| 阶段1～5正式候选隔离重放和逐项生产覆盖检查 | 五阶段重放通过，候选、冻结、证据索引和 Reviewer 数据摘要与历史记录一致。单独移除 151 项最低覆盖要求中的任一项均被拒绝。 |
| 后端 Maven reactor `test`，本地 Maven 缓存离线运行 | 退出 0，175 项通过，失败、错误、跳过均为 0。受限环境中 Surefire 报告延迟日志临时文件写入警告。 |
| 后端 Maven reactor `spotless:check` | 退出 0，根 reactor 与 common、app、bootstart 均成功。 |
| `pnpm test`、`pnpm build --outDir <隔离输出>` | 均退出 0。前端 86 项通过，Vite 报告 Comparison 产物体积提示。 |
| `jdeps --ignore-missing-deps -verbose:package -filter:none` | 三个后端模块成功。验证模块依赖方向，24 个有内部依赖的推演包未发现依赖环。 |
| 新版协议内容与断言对照 | 实际环回代理执行 LLM/MCP 各三个对照。各自的合法返回获接受，错误业务结果和普通 HTTP 被拒绝。MCP 的初始化交易无法支撑工具调用断言。 |

缺少、降级和未知协议版本反例使用各自匹配的冻结草案、清单摘要、候选登记和评审引用。内容反例重新生成外层证据摘要，实际在内容对账或断言匹配阶段拒绝。保留的原反例包含总体结论冲突、缺 HTTP/SSE、缺恢复对账以及普通服务冒充真实服务。环回协议测试用于匹配规则的开发验证，正式真实服务测试使用各自另行批准的配置执行。

原始记录留在本机独立目录 `backend/target/stage06-repair-02/`，摘要和实测命令随候选归档。待第三次独立验证确认实际充分性与原批准范围。 [测试记录](test-results.json) · [证据索引](evidence-index.json)
