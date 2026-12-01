# 第六阶段开工阻塞专项实施报告

本报告记录基础设施开发自测，提交独立 Reviewer 专项验证。实际批准、范围及原方案 SHA-256 见 [负责人批准记录](pre-freeze-resolution-approval.json) 和[获批原方案](pre-freeze-resolution.md)。

基础设施候选 Git SHA 由交付记录登记。

## 规则与两层冻结

| 指南 | 原 V3.0 SHA-256 | V3.1 SHA-256 |
| --- | --- | --- |
| 开发实施 | `ecd28ef55c442d3ae6472a274c7ad515ea7d7fbbb028f5727a9b4ed7b587c752` | `9c889bac605aad78cdbc7de3be68c957c55321d4366dedd4f9e94b072524dc15` |
| 独立验收 | `4a320377716bd4bab0a232b17311ee797c14b69fd40cf3821efc82bbdb65d9da` | `1dd28dfc9b5ab1d92eee667ddcac80c550c2dc2e46b697b528d42eefac19f888` |

`AGENTS.md` 与两份指南仅修订第六阶段开工授权、两次冻结、绑定审查和候选登记/验收。V3.0 原字节单独归档。阶段1～5的冻结输入仍按各自版本验证，阶段7～9的业务范围沿用原文。 [原版归档](resolution-evidence/v3.0/) · [开发指南 V3.1](../../../GASS_AI开发实施指南.md) · [独立验收指南 V3.1](../../../GASS_AI独立验收指南.md)

第一层固定 `business-contract.json` 的 `manifest` 投影和精确的 `executionBindings` 字段路径。保护范围涵盖完整检查、场景、断言、最低证据、历史夹具、条件及预算和独立审查职责。第二层完整清单以 `execution.businessContract` 绑定第一层 Git blob 和审查记录摘要。只允许补充已声明的命令、路径、夹具、测试和采集绑定，既有已固定的夹具和最低 JUnit 方法不能替换。每次绑定的前后 SHA-256、审查时点和 Reviewer 会话须构成连续链。

正式入口通过 `GASS_STAGE6_BUSINESS_APPROVAL` 从候选之外取得负责人实际批准的第一层提交和摘要。校验 Git 祖先、基线至第一层的业务代码差异、两层内容及时间顺序。第二层继续使用批准草案一致性和原候选登记校验。正例实际贯通两个冻结层和原 CLI，删除检查、降低预期、删除变体、变更预算/条件、移除历史夹具、缺少或篡改绑定审查和错序均有拒绝测试。 [两层校验](../../../../scripts/acceptance/stage6_binding.py) · [正反例](../../../../scripts/acceptance/test_stage6_binding.py)

## 真实产品采集

- 使用固定基线的生产 JAR 和前端构建。前端环回服务将实际浏览器请求转发到唯一受管 JVM。转发账本将 CDP 中的 REST/SSE 请求与后端路径关联。匿名及无效会话返回 401，正常登录和身份核验返回 200。凭证只在隔离运行内存中使用。
- CDP 独立观察主 frame、loader、hash 和同文档导航，捕获真实动态 runId 和游标。REST 与对应版本的独立快照核对，SSE 与持久事件逐条核对，DOM 校验真实选中运行和世界版本。真实产品样例涵盖两个独立文档窗口、一次同文档操作和合法共享。
- 已实现基线 Action 收据写入故障。隔离 SQLite 触发器在真实 Action 写入路径中造成 SQL 回滚，受管 JVM 的日志保留故障原因。新 JVM 对同库重新认证并重试，保留前后状态、事件、收据和幂等对照。6A 的研判队列及各实际故障点另按 `STAGE6-REGRESSION-PROOF` 绑定，当前适配未提供这些尚未实现的业务场景。
- 5 个原保护文件有变更，新增 5 个保护文件，保护集合由 13 项增加到 18 项。新增文件覆盖两层冻结、产品证据与受控转发及其专项测试。基线正例的两份驱动另由执行定义固定字节。通用 `stage_gate.py` 和 V2 类型化历史核验模块未修改。 [注册规格](../../../../scripts/acceptance/stage6_verifications.json) · [产品证据](../../../../scripts/acceptance/stage6_product.py) · [采集器](../../../../scripts/acceptance/capture_stage6.py)

## 实际验证

| 执行 | 结果 |
| --- | --- |
| `python -B -m unittest discover -s scripts/acceptance -p 'test_stage*.py'` | 81 项通过，退出 0。包含原 70 项和新增 11 项。 |
| 原独立夹具 `reproduce.py --case all` 与 `closeout/reproduce-v2.py --case all` | 原七个反例的缺陷行为在各自固定旧候选复现，原修复版本及 v2 对照重放通过。新版 CLI 另执行对应证据内容、结论、场景串用及 STATE_TRACE 负例。历史路径和预期原样保留。 |
| `stage6_infra_smoke.py` 原隔离 CLI | 正例退出 0，验证 7 项检查、5 条命令和 40 份证据，`nextStageAllowed=false`。既有反例覆盖缺状态、缺观测、证据串用、跨版本、受保护 blob 和报告结论。 |
| `stage6_infra_smoke.py --real-product` 真实 GASS 基线 CLI | 正例退出 0，验证 5 项隔离检查、3 条命令和 23 份证据，`executionMode=infrastructure`、`nextStageAllowed=false`。包含真实浏览器、真实 JVM、两层冻结。另有 8 个 CLI 拒绝对照，含错误业务契约、正式入口误用、场景复用、失效会话、runId、上游、SQLite 身份和故障缺失。 |
| `mvn -B clean package`、`mvn -B spotless:check` | 后端 175 项，29 份完整 reactor 原始 XML。生产 JAR 和 Spotless 均退出 0。 |
| `pnpm test --reporter=default --reporter=junit ...`、`pnpm build` | 14 套件 86 项通过，生产构建退出 0。隔离源码使用已安装的依赖缓存。pnpm 报告新 checkout 的路径元数据差异，Vite 报告大分包提示。 |
| 历史独立 Java 夹具与架构 | 从原档案按摘要恢复 23 份夹具，核对 19 个 XML 套件中的 53 个确切方法。隔离的 Java 重放退出 0，53 个方法均通过。POM、`jdeps` 依赖方向和历史无环断言退出 0。 |
| 固定历史范围及门禁保护核查 | 固定历史提交或归档报告，可信函数核对 151 项最低覆盖。修订草案仍为原 154 项、358 条关联、65 个变体。未修改相应历史报告和业务代码。 |

完整隔离 CLI 可在新输出目录重跑，入口为 [现有自测驱动](../../../../scripts/acceptance/stage6_infra_smoke.py)。分别执行原隔离模式和 `--real-product`，输入独立 Git 历史副本、JDK 21、Node、Chrome、SQLite JDBC 或 Maven/pnpm。详细路径、运行观察和原始/归档摘要记录在[证据索引](resolution-evidence/evidence-index.json)。文件内的私有本机路径已替换为相对占位符。完整原始物留在本机独立输出目录。

## 仍需完成的开工准备

- 独立 Reviewer 复验本候选，负责人之后决定是否登记可信基础设施、实际新基线及第一层契约。历史浏览器和并发夹具已在双隔离基线控制运行，正式候选仍须按独立目标实跑。历史 HTTP 比较需继续核对阶段2原始新增字段断言和阶段6同语义比较的调用关系。
- 6A 绑定请求、权限及逐故障点的实际方法，6B 绑定工作台 DOM/事件和独立预期，6C 绑定设备综合和实际收据/状态。每批由独立 Reviewer 审查后进入执行绑定记录。
- 真实 LLM、真实业务 MCP 和专项预算各有待批准决定。本轮协议回归使用环回夹具，正式配置、适用性与外部服务授权仍待负责人确认。
