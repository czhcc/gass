# Stage 7 第一次正式独立验收执行计划

本计划将执行入口映射至原冻结检查。检查输入、适用性、独立预期、通过标准和最低证据以[冻结清单](check-manifest.json)及其引用的原契约为准。

## 验收输入

- 用[候选登记](candidate.json)所列完整 SHA 创建干净检出，记录版本及工作树。以 `git merge-base --is-ancestor` 验证基线、冻结、7A、7B、7D 和最终报告优化的祖先关系。比对交接提交和候选的业务源码、测试、配置、锁文件及迁移。
- 读取 AGENTS.md、V4.0 两份指南、Stage 7 设计、冻结清单、四景独立预期、原累计映射、已批准的 local 模型与 MCP 预算，以及仓库外负责人开工批准。以原件与仓库副本的实际摘要对账。7D 检查点确认用于确定交接范围。
- 适用 38 项 G/S7 强制检查、151 项历史检查和 Stage 6.1 的 27 项专项。S7-C01～06 因 7C 延期按原批准不适用，历史 3 项原不适用保持原记录。真实外部 LLM 与真实业务 MCP 按原批准安排在独立里程碑，本轮继续执行确定性机制、本地 AgentScope 协议与本地 MCP。
- 所有原始结果按候选 SHA、实际环境、测试版本、角色、数据库及运行 ID、业务时点、证据序号、采集时间和摘要绑定。开发自测用于复现定位，独立 Reviewer 在另一个 Session 采集本轮正式证据与结论。

## 执行入口

命令从候选检出执行。示例中的工具路径、端口及输出目录按独立环境实际值绑定；测试应用、服务端点和 SQLite 数据库使用隔离本机实例。浏览器按实际页面选择器定位，不修改冻结预期。

| 编号 | 命令和输入 |
| --- | --- |
| GIT | `git rev-parse HEAD`、`git status --porcelain=v1`、`git diff --name-status <baseline> HEAD`、`git diff --name-status <candidate> <handoff>`。以 Git blob 原始字节复核指南、设计、冻结清单、批准和累计映射。 |
| JVM | JDK 21 下，在 `backend` 执行 `mvn -B verify`。开发复跑采用 `-o -s <可复用的本地 Maven settings>`。存档 Surefire XML、完整测试方法、Spotless、依赖解析和实际退出码。对于下表所列专项，保留实际用例名与断言，必要时用 `-Dtest=<测试类或方法> -Dsurefire.failIfNoSpecifiedTests=false test` 单独复跑。 |
| ARCH | 设置 `GASS_REVIEW_JDEPS=<JDK 21 jdeps>`，运行 `python -B docs/development/acceptance/stage-06/resolution-evidence/architecture.py`。对照允许的 `bootstart → app → common` 及业务包依赖。 |
| WEB | 在 `frontend` 执行 `pnpm install --frozen-lockfile`、`pnpm test --reporter=default --reporter=junit --outputFile=<结果 XML>`、`pnpm build`。开发复跑在有完整缓存时加 `--offline`。 |
| HISTORY | 仓库根执行 `python -B review-fixtures/stage-06/run-historical-proof.py --output <隔离目录>`。设置 `GASS_STAGE6_JAVA`、`GASS_STAGE6_MAVEN`、必要的 JSON 参数数组 `GASS_STAGE6_MAVEN_ARGS`、`GASS_STAGE6_BROWSER`、候选 `GASS_STAGE6_FRONTEND_DIST` 及 `STAGE6_SOURCE_SHA`。存档原样及类型化 JUnit、真实 JVM/HTTP/SSE、SQLite 和各条原始业务观测。 |
| OBJECTIVE | 设置 `JAVA_HOME`、唯一 `GASS_7A_REPLACEMENT_RUN`，执行 `python -B docs/development/acceptance/stage-07/7a/fixtures/replacement-discovery.py`。另用 `pwsh -File docs/development/acceptance/stage-07/7a/fixtures/replacement-browser.ps1 -Session <运行> -Cli <本机 Chromium CLI>` 从创建场景页面输入自然语言目标、确认草案、创建真实运行并复核查询及证据。原始夹具含改名、多候选、不可用、无授权、覆盖未知、仅一般查询等对照。需要检查本地模型无效响应、澄清和高级配置时，使用同目录 `natural-language/nl-demo.py` 及其 `nl-browser.ps1`、`nl-advanced.ps1`。 |
| FOUR | 用候选构建产物，设置 `JAVA_HOME` 及唯一 `GASS_7D_REPORT_RUN`，执行 `python -B docs/development/acceptance/stage-07/7d/final-expression/fixtures/preview.py`。它顺序复用 7B/7D 夹具，覆盖自然语言设备发现、真实授权干预、同基线分支、双 JVM 幂等、传播控制与失败/未执行、路径并列及银行两种币种。核对 `inputs.json`、`business-reports.json`、`device-7b.json`、`propagation-7b.json`。独立 Reviewer 应对照冻结预期核验每个实测状态、收据及报告断言。 |
| COMPARE | FOUR 的真实候选确认、预算、排序、拒绝、零基线和不同评价时点对照。另执行 `python -B docs/development/acceptance/stage-07/7b/fixtures/scheme-comparability.py`，用唯一 `GASS_7B_COMPARABILITY_RUN` 验证真实外部知识读取/导入、规则、契约及授权差异。人工确认入口从同一设备研判的「验证此方案」进入，逐一实际提交、运行、比较和定位，复用 FOUR 的独立预期作对账。 |
| AUTH | 执行 `python -B docs/development/acceptance/stage-07/7d/fixtures/report-authorization.py`，设置唯一 `GASS_7D_AUTH_RUN`。保留本地 MCP 的原授权与真实撤权、相同历史坐标前后 HTTP、SSE、SQLite 行、兄弟分支、无写入和模型调用计数。配合 WEB 的 BusinessReport 延迟返回、错误引用和跨运行用例，明确真实执行与确定性时间注入的证据边界。 |
| CHROME | 在真实 Chromium 运行 `pwsh -File docs/development/acceptance/stage-07/7d/final-expression/fixtures/browser.ps1 -Session <FOUR 运行> -Cli <本机 Chromium CLI>`。1440×900 复跑后归档，在相同产品数据的另一个隔离浏览器页面用 1920×1080 重跑。脚本前置复用 `7a/fixtures/replacement-browser.ps1` 的视口设置，保留相同步骤和业务断言，仅对独立临时脚本的视口作 `1440x900 → 1920x1080` 替换。保存完整报告文本、截图、运行身份及真实因果链接。按 S7-24 另复核键盘焦点、中英、旧 Studio、三视图、异常与不可比结果。 |
| S61 | 逐项采用 [Stage 6.1 执行计划](../stage-06-1/formal-execution-plan.md)的 GIT、ENGINE、FRONT、GRAPH、PRODUCT、BROWSER、DEVICE、RECOVERY、EMPTY、SAFETY、HISTORY 入口，替换为本次候选产物。路径、跨运行、证据定位等与 Stage 7 的重叠按冻结映射绑定；各行未被同一观测覆盖的部分需要补跑。 |

同机有多个演示实例时，将 Python 启动脚本作为候选中的只读输入，在隔离临时副本更换端口。FOUR 启动脚本的默认前端/后端是 30207/30407。本次开发自测用 30217/30417。OBJECTIVE 默认 30183/30383，本次用 30227/30427。保持 HTTP 本地访问与独立 SQLite。独立 Reviewer 应记录实际端口和本地副本差异。AUTH 和 COMPARE 共享一组默认端口，串行或各自分配未使用端口。

## 逐项执行映射

表中的观察是执行线索，逐项打开冻结 `checks[].id` 核对其全部场景、独立预期、通过规则及最低证据。

| ID | 执行入口及重点证据 |
| --- | --- |
| G-01 | GIT。基线与候选祖先、冻结摘要、受控批准原件、既有正式准入及候选身份。 |
| G-02 | GIT + JVM。检查实际源码差异、已批准 7A/B/D 范围、配置与预算以及无业务发布行为。 |
| G-03 | ARCH + JVM。Maven 模块、应用包边界、技术栈及架构依赖。 |
| G-04 | JVM + FOUR + AUTH。本地运行依赖、模型/Provider 配置、真实启动及异常恢复。 |
| G-05 | JVM。JDK、命令和全量 JUnit 原始结果。 |
| G-06 | WEB + CHROME。锁定安装、全量前端断言、生产构建和实际工作台。 |
| G-07 | JVM + HISTORY + FOUR。SQLite 迁移初始化、既有历史、旧目标与版本兼容。 |
| G-08 | JVM + OBJECTIVE + AUTH + FOUR。原读写 API、错误反馈、兼容性、权限窗口及版本判断。 |
| G-09 | AUTH + JVM + WEB。授权、无权调用、输入验证、权限撤销及敏感信息保护。 |
| G-10 | HISTORY + FOUR + COMPARE。Action 原子性、幂等、同库 JVM 重启、暂停与终止、时钟及历史读写。 |
| G-11 | HISTORY + S61 + FOUR。全部适用历史与专项累计回归，按条关联测试、真实观测或经批准的历史引用。 |
| G-12 | GIT + JVM + WEB + ARCH。仓库规则、格式检查、提交范围、工程证据及原始测试约束。 |
| G-13 | GIT + FOUR + AUTH + CHROME。实际结果与候选、用例、运行、时间、版本和收据绑定。 |
| S7-01 | JVM 的 `RunTerminationIntegrationTest`、`Stage7EvaluationIntegrationTest` + FOUR。旧目标和 CEL 四种结果分开核对，运行结束与目标成功分别验证。 |
| S7-02 | JVM 的 `Stage7BusinessReportTest`、图谱证据专项 + FOUR + CHROME。实际业务事实的分类、定位和只读历史。 |
| S7-03 | JVM 的 `Stage7MetricTest`、`Stage7EvaluationIntegrationTest` + FOUR。按实际定义复算全部聚合，包含金额单位、分组、零分母和缺失。 |
| S7-04 | JVM 指标专项 + AUTH + HISTORY。隔离导入与提交 Action，对账来源、导入增量、Action 增量与实际影响。 |
| S7-05 | FOUR + COMPARE。同基线事件、人工确认、真实干预收据、后续传播及同刻分支对照。 |
| S7-06 | COMPARE + AUTH + CHROME。异基线、规则、授权与评价差异的证据，明确没有无依据的收益。 |
| S7-07 | JVM 的运行终止专项、评估集成测试 + FOUR。终止原因、未执行事件、时点未到、预算或覆盖限制。 |
| S7-08 | FOUR + HISTORY。同记录输入重复执行，记录评估实际数值；只读历史前后核对事件、模型和外部源调用。 |
| S7-09 | JVM 的 `Stage7EvaluationIntegrationTest` + OBJECTIVE。保存修订、更改场景后正确读取冻结历史定义、旧证明和实际来源。 |
| S7-10 | OBJECTIVE + JVM 的 `ObjectiveGraphQueryTest`、报告与评估测试 + CHROME。文字证明、CEL、指标数据和证据坐标各自核验。 |
| S7-11 | COMPARE。逐项记录无法比较的原因，同冻结时点、规则、权限、知识、契约和真实指标对照。 |
| S7-12 | GIT + FOUR + AUTH + HISTORY。记录实际本地模型/协议/MCP、业务假设及未校准限制；核对另行授权边界。 |
| S7-13 | FOUR + CHROME + JVM。结论、确定性指标、业务限制、成功/失败/中断/未执行及未知的明确表达。 |
| S7-14 | OBJECTIVE + WEB 的业务目标草案测试。自然语言原文、解析、范围、不明确或冲突、权限与人工确认及修订历史。 |
| S7-15 | JVM 的 `Stage7MetricTest`、`Stage7EvaluationIntegrationTest` + WEB。独立计算全部聚合、货币/单位/缺值、数值字段、CEL 及越权和非法参数。 |
| S7-16 | JVM 的指标专项 + FOUR + HISTORY。实际传播、受影响对象、持续/恢复、同刻多事件、未到评价时点、导入与 Action 分离。 |
| S7-17 | COMPARE + JVM 的 `SchemeEffectsTest`。对照差值、百分比、零分母、可比性和结果绑定。 |
| S7-18 | FOUR + CHROME。共同 T1/v3 到 T3，流程 C 的实际状态、A/B 剩余故障、E 不变、启动 D 的收据及对照。 |
| S7-19 | FOUR + CHROME。独立复算 4、1、4 和 75%，失败、未执行、并列、实际候选范围与 C 到 D 的真实因果。 |
| S7-20 | FOUR + JVM 的报告/图谱测试 + CHROME。业务里程碑、状态变更、事件、因果、措施和技术证据对账。 |
| S7-21 | FOUR + CHROME。设备、传播、路径、银行报告的原目标、结论、历史、风险、金额与证据，并逐条与原始事实核对。 |
| S7-22 | AUTH + JVM 的报告测试 + CHROME。模板报告的可复现结果、无模型写入口、拒绝伪造事实、原评价保护。按冻结条件判定可选模型表达；保留实际本地模型草案输入及非法输出对照。 |
| S7-23 | AUTH + WEB 的 BusinessReport/GraphEvidenceWorkbench/RunStudio + HISTORY。真实撤权和历史窗口、权限失效、迟到响应、跨运行及只读回放。 |
| S7-24 | CHROME + S61。两个视口、键盘与中英、五区布局、业务/技术视角、旧 Studio、证据高亮和异常状态。 |
| S7-25 | CHROME + 负责人独立原件。在本次正式候选查看设备业务目标、过程、结论、路径、传播比较及技术证据，实际回答冻结要求的七个业务问题。 |
| S7-C01～S7-C06 | GIT。逐条按原负责人批准和冻结原因登记不适用，保留各检查 ID 和原标准。 |

## 累计回归与负责人签认

- 依次解析[累计映射](cumulative-regression-map.json)的 `historicalChecks`、`verificationLinks`、`frozenVariants`、`stage61Checks` 及不可变源定位器。保留 154 个历史 ID、358 条原验证关联、65 个冻结变体及 27 个专项 ID。原批准的 3 个历史不适用项照原登记。
- 先运行 HISTORY 和 S61，再按冻结映射的受影响面及 `candidateDisposition` 登记每项的实跑、批准引用或待补证。对于引用，记录原始版本、原证据的实际位置和 SHA-256、覆盖差异及批准来源。存在缺口按 BLOCKED，已发现真实缺陷按 FAILED。历史原样 110、类型化 36 是执行套件的实际方法数，按映射逐项覆盖与计数条件核验。
- 维持阶段 6 原自动门禁的 **BLOCKED / 退出码 2 / nextStageAllowed=false** 历史记录。Stage 7 使用原批准的 V4.0 独立验收与负责人准入机制。
- S7-25 时由负责人对准确候选亲自操作，核对目标、过程、研判发现、措施、效果、风险、依据限制，检查路径、传播排名、报告及技术证据。签认需带候选完整 SHA、所看视口及运行、操作时间、实际判断和证据摘要，保存仓库外独立原件。7D 开发检查点记录用于锁定交接范围。独立技术结论及负责人正式准入分别登记。
