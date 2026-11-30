# 第六阶段门禁基础设施第一次缺陷修复

状态为第一次缺陷修复完成，待第二次独立验证。失败候选为 `52b55444f9ae9874614b3f9d710200a2c764b85b`。[第一次独立验证](../gate-adaptation-verification.md)及其[原证据索引](../gate-adaptation-evidence-index.json)已归档于 `cb2c517178cf32969285978dd71f6dc2fa2fb7e0`。保留原三项独立发现及其判断。

本次修复候选完整 Git SHA 为 `e76a4f2a25e6d256308fbdaecd0162fe75872fd9`，在本地分支 `docs/stage-06-gate-adaptation-plan` 登记。候选后续提交补充文档坐标，受保护工具摘要见 [修复证据索引](evidence-index.json) 的 `testedToolFiles`。

## 原样复现及修复

先按独立索引逐文件核对 274 份 SHA-256。在隔离目录逐字节导出旧候选门禁，原样复制 IV-080、IV-029、IV-025 及其执行辅助文件。使用 Python `-B <夹具名>.py run` 依次复跑真实运行证据、运行反例和条件项反例。旧候选接受五个应拒绝的控制项。之后先加入回归测试，初次运行在适配模块尚未实现时退出 1。

| 独立发现 | 旧候选实测及根因 | 修复 |
| --- | --- | --- |
| S6-GATE-INFRA-001，MAJOR | 重算摘要后，无真实 HTTP/SSE 及无故障、无状态轨迹仍通过。条件项开启时，把普通本地服务响应同时用作 LLM 或 MCP 证据也通过。原 `verify_runtime_reports` 核对摘要、身份和非空轨迹，缺少执行内容契约。 | `stage6_evidence.py` 校验按类型冻结的契约。浏览器使用受保护 CDP 采集器记录实收 HTTP/SSE，并将命令报告、真实运行的前后端和渲染结果与独立后端状态核对。JVM 由采集器向指定进程实际注入故障，按获批的故障位置、独立前后快照、数据库身份和业务收据对账。 |
| S6-GATE-INFRA-001，真实条件 | 旧门禁接受明确表示外部请求未执行的本地控制。 | 分别绑定负责人批准的 LLM、MCP 配置。采集代理只转发到批准的端点，记录实际协议、配置摘要和请求响应摘要。验证模型及回复、MCP 握手及批准工具调用，业务断言引用独立交易 ID。私有化部署依批准配置和实际协议核对。 |
| S6-GATE-INFRA-002，MAJOR | 原样反例把总体改为 FAILED、保留全绿明细，`verify_review` 仍接受。 | 阶段6要求 Markdown `总体结论` 与 JSON `status` 均明确且一致。只有总体 PASSED 才继续审核检查、缺陷和实测证据。带序号的 V3.0 标题可用。总体状态纳入阶段6评审摘要。 |
| S6-GATE-INFRA-003，MINOR | Windows 的 `git archive` 实际输出与受保护 Git blob 的换行字节有差异。 | 实施报告改为逐文件按二进制读取 Git blob 并核对摘要。隔离 CLI 打包步骤使用同一过程。 |

实测捕获链将通用身份及原始摘要同 `capture.proof` 分开登记。浏览器以 `STAGE6_BROWSER_TARGET` 指定的 DevTools 页面运行。独立观察端读取请求、EventSource 事件及冻结选择器指定的 DOM 字段，与场景报告和后端状态对账。恢复契约包含状态及故障端点、实际故障位置、预期效果收据及比较字段。真实服务契约按条件审批单独登记，支持 OpenAI Chat/Responses 非流式和 MCP HTTP JSON-RPC/SSE 响应。测试夹具使用 `STAGE6_PROTOCOL_ENDPOINT` 并引用 `STAGE6_PROTOCOL_LEDGER` 的独立交易 ID。外部凭证通过测试环境传递，归档保留响应摘要与脱敏结构。

## 样例 CLI 贯通

从实际仓库创建隔离 Git 样例并保留阶段1～5的候选祖先和历史报告。样例冻结完整的四项基础设施检查与三条实际采集命令，登记独立候选并逐字节导出可信工具。从独立工具目录运行真实 Stage Gate CLI，读取候选登记、冻结摘要、证据索引、总体及逐项结论和实际命令。Chrome 加载编译产物、接收 HTTP 与 EventSource 数据，采集器对照页面及后端状态。真实 JVM 在事务插入后回滚，两次启动同一 SQLite，按独立 SQL 读取的收据对账。

样例以 `--infrastructure-fixture`、独立仓库标记、专用报告输出进行隔离。正向退出 0，`executionMode=infrastructure` 且 `nextStageAllowed=false`。常规阶段6入口拒绝样例输入，继续使用 151 项生产覆盖规则。该 CLI 实跑覆盖样例冻结范围，正式阶段6全量业务检查和真实服务联调由获批的正式验收执行。

反向记录包含删除必要证据、缺 SSE、空泛 HTTP、缺场景断言、缺前后状态或故障、缺浏览器与后端对账、总体 FAILED/BLOCKED、总体与明细或 Markdown 冲突、开放 MAJOR、错误候选及命令。内容反例重新计算测试报告、采集索引与证据摘要，以区分内容拒绝与文件损坏。具体诊断见 [证据索引](evidence-index.json)。

## 开发验证

| 命令或检验 | 实际结果 |
| --- | --- |
| `python -B -m unittest discover -s scripts/acceptance -p 'test_stage*.py'` | 退出 0。62 项通过，原 53 项断言保留。新增对照包含获批私有地址的协议验证、真实环回测试服务的协议正反向及摘要对照。 |
| `python -B scripts/acceptance/stage6_infra_smoke.py --output <独立目录> --java <JDK> --node <Node> --chrome <Chrome> --sqlite-jar <SQLite驱动>` | 退出 0。真实 CLI 样例 1 个正例、15 个拒绝反例。 |
| `mvn -B test` | 退出 0。后端全量 175 项，无失败、错误或跳过。 |
| `mvn -B -pl app,bootstart spotless:check` | 退出 0。两个模块均通过。 |
| `pnpm test`、`pnpm build --outDir <隔离输出>` | 均退出 0。86 项通过，Vite 仍提示 Comparison 分块体积。 |
| 源码模块方向、`jdeps --ignore-missing-deps -verbose:package -filter:none` | 退出 0。编译产物未发现模拟包依赖环，模块方向符合既有架构。 |
| 原阶段1～5正式通过记录的隔离重放 | 5 份结果均核对一致，候选、适用检查数及冻结/索引/Reviewer 载荷摘要匹配归档。 |

实际平台为 Windows。Chrome、JVM 和协议试验使用隔离数据及环回夹具，正式真实 LLM/MCP 条件待负责人批准相应配置。两项 MAJOR 的关闭及适配通过待第二次独立验证决定。
