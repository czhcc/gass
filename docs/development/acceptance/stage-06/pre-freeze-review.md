# 第六阶段验收清单冻结前审查

**结论为尚不具备正式冻结条件。** 已完成覆盖核对和下列基线预检。真实产品与可信 v2 的浏览器、认证快照及恢复接口仍有阻塞，部分执行契约和独立夹具未完成绑定，条件项和预算待项目负责人确认。

| 核对项 | 结果 |
| --- | --- |
| 正式基线 | `e5f717dd6725715609748ae30c9f5a715531c103` |
| 可信门禁 | `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc`，13 个受保护 Git blob 逐项匹配，证据契约 v2 |
| 检查范围 | 原 154 项、358 条验证关联和 47 个 verification ID 全部保留。151 项生产最低覆盖通过可信函数核对。原 65 个场景变体新增了到断言和证据的明确映射。 |
| 原草案 SHA-256 | `baf783acc7a1cac892030e6657c42d11e328232999de5ae2c916350666aeca26`，原登记提交 `91015bff64055bceef2365ab16c66e317e8a0ec1`。 [原始字节](pre-freeze/original-draft.json) |
| 修订草案 SHA-256 | `bd2b5d30b93aa05a7c0ad4c449ceb8d891a5faee8b4775058921a56c52bb1f92` |

[修订草案](check-manifest.draft.json) · [原始夹具和摘要](pre-freeze/fixture-index.json) · [结构预检输出](pre-freeze/precheck-results.json)

## 真实工作台与 v2 的表达差异

在隔离 SQLite 上启动基线 Spring Boot 产物，以同源方式服务实际生产前端构建。用真实登录会话创建合成泄密运行，Chrome CDP 实际观测工作台。已登录的 `GET /api/runs/{runId}/state` 和 `/api/runs/{runId}/stream?after=2` 均为 200。匿名状态读取返回 401，可信校验函数 `validate_snapshot` 拒绝。实际收到了名为 `simulation` 的 SSE（序号 3）。运行选择框、状态、世界版本和事件详情均出现在 DOM。首次探针在初始化管理员就绪前登录返回 401，新库上等待初始化完成后重跑通过。 [观察脚本](pre-freeze/fixtures/browser/product-probe.mjs) · [真实观测](pre-freeze/observations/product-observation.json)

- **拓扑和鉴权。** 实际前端以同源路径访问 `/api`。受保护 v2 要求前后端不同监听端口，并只接收直接后端地址的 CDP 请求。直接快照在业务驱动前及各场景采集，当前读取没有业务会话。单纯静态文件服务无法路由同源 API。
- **路径和导航。** 运行 ID 由服务端生成，SSE 游标随运行变化。v2 在同一个 verification 内固定 HTTP、SSE 和快照路径，仅支持在导航路径内替换后端地址。实测主 frame URL 为 `/`，`#/studio` 在独立片段中。只切换 hash 未生成新 loader。要求独立业务、身份或新订阅的场景保留 distinct。合法 reuse 只能引用同一已核对场景的充分观测。
- **证据信号。** REST 状态有 `entities, relations, runId, simulationTime, version`，SSE 有 `agentId, eventType, payload, runId, sequence, simulationTime`。共有两个字段，无法据此对账状态版本、队列、收据和来源。v2 当前要求 REST、SSE、DOM 和快照字段逐值相等。设备综合 `device-state` 还需要实际前后状态及事件、收据或查询见证。S6-34 的历史零写入需要实际请求方法清册，重连与权限需要消息和响应生命周期与后端序号对账。

最小必要支持为独立采集器建立真实只读会话，校验同源或可追溯转发的实际路径，按场景绑定真实 runId、游标、主 frame 和 hash，并分别断言 REST、SSE、DOM 和业务见证的实际语义。保留独立场景及共享证据边界。受保护采集及校验逻辑的调整须另行批准并独立验证。不存在用于替换实际产品的状态页面或虚构接口。

## 多故障点与 STATE_TRACE

保留受管双 JVM、同一隔离库和实际主故障。S6-18 等独立故障点、恢复变体和无故障对照分别绑定到原有 `STAGE6-REGRESSION-PROOF`。每次保留真实运行身份、注入位置及命令、故障前后 PID、库标识、状态快照、队列/租约、审计和业务收据。无故障对照记录实际零次注入。v2 主采集固定在第一个周期向单一 `faultPath` POST 并直接读取状态。实际 6A 注入入口、认证读回和逐故障点驱动仍待确认。

正式历史回归使用 `historical-regression`。修订稿绑定第五阶段 14 项自然语言、6 项排名域、19 项执行证明的原始文件和夹具摘要，并登记稳定的预期查询投影。另补充了历史分支重导、真实点查、同币种一分转账和重启无重复效果等通过要求。候选的 `STAGE6_MEASUREMENT` 须通过真实 API、SQLite、进程或 JUnit 生成，并和本次 `STATE_TRACE` 对账。剩余历史类型化预期和设备综合的多源前后见证仍需真实绑定。

65 个变体已逐项登记 verification ID、断言、通过标准及证据类型。S6-34 单列 SSE 重连、运行切换及权限变化、历史回放零写入、简中和英文、错误/未知事件处理以及键盘和焦点。实际产品验证仍待相应业务及观测契约就绪。

## 已执行的预检

| 命令或实际观测 | 结果 |
| --- | --- |
| 隔离基线 `mvn -B test`，用哈希固定的独立 `mvn.cmd` 调用真实 Maven | 退出 0，29 个原始 XML，175 项，失败、错误和跳过均为 0。逐份哈希后按原 suites 生成固定名 `maven-junit.xml`，可信定义、执行步骤、套件和日志统计校验通过。候选待用相同方式在全新 checkout 实跑，所产 XML 全量采集。 [结果](pre-freeze/observations/maven-precheck.json) |
| 第二个隔离基线 `mvn -B test`，加入原样历史终止夹具 | 首次退出 1，覆盖测试服务的开发默认值造成既有鉴权测试 22 项失败。保留该隔离基线的原启动配置并为原样夹具使用同一合成鉴权值后，新 checkout 退出 0，30 个原始 XML、177 项，失败、错误和跳过均为 0。可信采集登记 `TEST_REPORT` 及 `REPORT_INVENTORY`，新增套件及原始 XML 摘要均核对。 [重跑结果](pre-freeze/observations/maven-addon-precheck.json) |
| 基线 `pnpm test --reporter=default --reporter=junit --outputFile.junit=<隔离目录>/frontend-junit.xml` 的实际 XML | 86 项、14 套件。4 个最低必验套件的 30 个精确方法名与可信 JUnit 校验相符。 |
| `java @graph-fixture-arguments.txt` 和 `java @evidence-fixture-arguments.txt` | 在隔离基线上还原真实 Maven classpath 后，两个原 Java 夹具均退出 0，可信门禁日志断言通过。 [结果](pre-freeze/observations/legacy-java-precheck.json) |
| `mvn -B -pl bootstart -am -Dtest=ReviewerStage3TerminationFlowTest -Dsurefire.failIfNoSpecifiedTests=false test` | 从阶段3独立原始 EV-135 XML 补齐两个参数化名称。第一次服务与夹具的密码来源不一致，两个登录断言返回 401。以同一个运行时随机合成值重跑后退出 0，两个名称逐字匹配。 [结果](pre-freeze/observations/stage3-termination.json) |
| 历史 HTTP、并发及浏览器原夹具恢复 | 原始摘要和归档摘要核对一致。HTTP 绑定含实际执行及有效参数断言的 EV-210，EV-212 独立归档。历史浏览器的固定数据仅用于兼容回归。两侧执行拆分、每侧的 9 项原断言及独立截图、HTTP 两侧真实身份及比较路径、并发单份 JSON 输出仍需运行适配。 |
| `tool_versions.py`、`review_evidence.py SHA-256` | 两个脚本退出 0。可信 ENV 日志校验核对了 JDK、Maven、Node、pnpm 和 Python 版本。摘要工具独立重算 3 份实际预检观测的 SHA-256。 [结果](pre-freeze/observations/legacy-helper-precheck.json) |
| `python -B -m unittest discover -s scripts/acceptance -p 'test_stage*.py'` | 本轮重跑现有门禁及架构回归，70 项全部通过，退出 0。仍需完成正式 `STAGE6-GATE-TEST` 对隔离反例、候选和报告的独立绑定。 |
| 可信函数核对覆盖、基础设施与 v2 结构 | 151 项最低覆盖及 13 个 Git blob 匹配。对 46 个命令定义调用 `verify_definition`，36 个结构通过，10 个仍缺必需绑定，捕获定义余 232 个待绑定空值（含两个待定条件项）。同一预检另对 v2 类型契约分别调用校验函数。结构通过的旧夹具仍需核对实际运行绑定。 [逐项结果](pre-freeze/precheck-results.json) |

在仓库根目录，以批准提交精确导出的工具运行：

```powershell
python -B docs/development/acceptance/stage-06/pre-freeze/precheck.py `
  --tools backend/target/stage06-pre-freeze/tools `
  --evidence backend/target/stage06-pre-freeze `
  --output "<新的独立预检输出路径>"
```

脚本退出 0，报告结论为 `BLOCKED_NOT_READY_TO_FREEZE`。未来业务的正式验证需要真实候选及冻结批准。当前保留草案、原始版本和实际预检证据。

仍有 10 个命令定义缺少冻结所需的绑定。架构、门禁复验、权限和任务请求缺可审查的独立夹具。浏览器、设备综合、JVM 恢复和累计状态证明还缺实际观测契约。真实 LLM 和业务 MCP 的执行材料取决于分别批准的适用性与服务配置。历史 HTTP、并发、数据库重开和浏览器的原样夹具已恢复，双方执行和产物格式仍待核验。

## 待负责人决策和执行阻塞

| 待确认 | 草案登记 |
| --- | --- |
| S6-C01 真实 LLM | 建议纳入。仍需提交真实 provider、模型 ID/版本、SDK 协议、端点与出站边界、运行时凭证引用、实际可运行性及费用上限。现有 SDK 路径由 AgentScope OpenAI Chat 提供。 |
| S6-C02 真实业务 MCP | 建议暂不纳入，决定保持待批准。若纳入，须单独确认真实只读端点、工具映射、凭证引用、脱敏数据及权限、调用预算和无外部写证据。 |
| 模型与研判预算 | 专项建议单次输出 8192 Tokens、每运行 50 次模型请求、活跃 600 秒、启用总输出预留 100000 Tokens、每运行接纳研判 20 个、每个研判接纳委派 5 次。既有产品默认保留。 |
| 执行绑定 | 浏览器和认证快照适配、主和逐故障点注入、历史运行适配、独立可执行套件、剩余 v2 状态预期和真实服务配置。逐定义的必需空值在预检记录中列出。 |

层级 SDK 调用前按运行累计请求，旧平级模式沿用下一次决策预估。总输出额度按单次配置上限预留。每次预留 8192 时，100000 只容许 12 次完整预留，第 13 次可能先触及 Token 上限。现有委派按轮计数。6A 需要增加每运行唯一接纳请求数和每个持久化请求的接纳委派数，并明确合并、重试、重启及取消时的计法。Mock 以小预算分别触发各边界，核对准确原因、待办和无业务副作用。

## 独立 Reviewer 核对

独立 Reviewer 从仓库根目录，以 Python 3.12.7 运行上面的命令，输出到 `backend/target/stage06-pre-freeze/independent-precheck-cea60c86b5f446b4b137472632a3df09.json`。退出码为 0。独立输出 SHA-256 为 `a011c78232889277cc2a119c350e28f598e007719d2f05f2b03ccb5694b010ed`，与归档预检逐字节一致，结论为 `BLOCKED_NOT_READY_TO_FREEZE`。

独立核对覆盖和 v2 定义、夹具来源及摘要、Maven 实际 29/30 份 XML、Vitest 方法名、可信基础设施和历史最低覆盖。另独立运行 `review_evidence.py SHA-256` 重算三份预检观测及输入索引摘要，退出 0。Review 建议在真实浏览器及恢复观测、可执行夹具、历史运行适配和负责人两项独立决定完成前保持阻塞。
