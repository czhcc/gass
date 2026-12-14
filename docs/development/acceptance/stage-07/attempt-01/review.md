# GASS Stage 7 第一次正式独立验收

**结论为 BLOCKED。暂不建议负责人批准正式准入。** 38 项适用必验中 35 项通过、3 项阻塞。尚未确认产品缺陷。历史证据缺口、S7-23 的浏览器迟到响应窗口及 S7-25 负责人签认均需补齐。

| 身份 | 核对值 |
| --- | --- |
| 正式候选 | `5ddf92432a1ea10c2128a144bdf614084f45d123` |
| 业务开发基线 | `32ef4959c30c60f8c7fc75f493572ea2f32b118e` |
| 原冻结提交 | `603c171af53e11e48c733195c1ad0102de05a832` |
| 冻结清单 SHA-256 | `8d849f0be40b3494882c8595958d33d44ccee6d76f75b0fc83b1772700199d37` |
| 交接登记 | `94b9da19415c0a571e8d6e082dee07fa54d88ad7` |

指定候选在独立检出中执行，开始和结束时 Git 工作树干净。候选到交接登记只有 6 个文档差异，业务、测试、配置、依赖、迁移和夹具内容一致。仓库外开工批准原件的 SHA-256 为 `c6412b8dd659e985b709da24e4a0f2aef4ea30e53294f20e2d09e102b7e0d2dc`，与登记完全一致。阶段6和 Stage 6.1 正式准入记录及五份累计映射输入均已按原版本核对。 [输入审计](target/input-audit.json) · [结束工作树](target/final-worktree.txt) · [历史输入](target/historical-source-audit.json)

批准范围为 7A、7B、7D。六项 7C 条件检查按原批准记为 NOT_APPLICABLE。真实外部 LLM 和业务 MCP 保持原适用性，本次调用为 0。本地 AgentScope 与本地 MCP 经真实 GASS 服务运行。 [独立协议记录](target/product/objective/protocol-operations.json) · [原样设备夹具](target/actual-history/measured/device/device-observations.json)

## 工程和累计业务回归

| 执行 | 实际结果 |
| --- | --- |
| Maven `-B verify` | 238 项，失败、错误、跳过均 0，退出 0 |
| Spotless / 架构 | 均退出 0，模块依赖为 bootstart → app → common |
| pnpm 11.25.0 锁定离线安装 | 按候选 packageManager 和原锁文件，校验完整性，退出 0 |
| Vitest / 生产构建 | 129 项，失败、错误、跳过均 0，测试与构建均退出 0 |
| 历史原样测试 | 110 项，失败、错误、跳过均 0，退出 0 |
| 历史类型化证明 | 36 项，失败、错误、跳过均 0，退出 0。保存候选原始 Surefire 和状态观测 |
| 既有门禁测试包装器 | 111 项，退出 0 |
| 第六阶段原请求与权限夹具 | 原请求 16 冻结方法及 11 个对照实际通过，权限夹具退出 0 |
| 原迟到 Action 独立夹具 | 退出 0，保留 lease／版本保护原断言 |

前端依赖安装复用候选锁文件对应的本地内容寻址缓存。原历史 JVM 采集器曾受共用临时目录写入限制影响，使用独立可写的 JVM/Surefire 临时目录复跑并取得候选原始测试、退出与观测。历史业务标准和原断言保持原样。Git 测试差异审查保存在证据目录。 [Maven](target/maven-verify.log) · [Spotless](target/spotless.log) · [架构](target/architecture.log) · [前端命令](target/frontend-steps.json) · [Vitest](target/vitest.xml) · [原样日志](target/actual-history/original/original-junit.log) · [类型化证明](target/typed-proof-current/junit.xml) · [测试差异](target/test-diff.patch)

| 累计核对 | 完成情况 |
| --- | --- |
| 前六阶段 154 项（151 项适用） | 138/151 通过，0 失败，13 阻塞，另有 3 项原批准不适用 |
| 358 条关联（355 条适用） | 342/355 通过，0 失败，13 阻塞，另有 3 项原批准不适用 |
| 65 个冻结变体 | 61/65 通过，0 失败，4 阻塞 |
| Stage 6.1 专项回归 | 24/27 通过，0 失败，3 阻塞 |

60 个历史浏览器窗口逐个执行，旧采集包装器有 10 个退出 0。其他窗口保留了原始退出码及日志。使用同一冻结输入和候选重新取得 T0/v0 空图、同页跨 JVM、原设备正对照等原始观测。旧转发启动及路由定位问题等无法用原始断言完成的窗口继续记为 BLOCKED。三个原门禁基础设施历史专项按照冻结映射引用版本相同且受保护的独立通过材料，111 项原门禁单测为本轮实际执行。 [累计逐条明细](cumulative-regression-coverage.json) · [60 窗口执行索引](target/raw-historical-window-index.json) · [原门禁历史引用](target/historical-gate-authorized-reference.json)

### 仍缺充分证据的历史断言

- E2E-I · `e2e-i-observed`
- S6-04 · `s6-04-observed`
- S6-06 · `s6-06-observed`
- S6-07 · `s6-07-observed`
- S6-09 · `s6-09-observed`
- S6-10 · `s6-10-observed`
- S6-27 · `s6-27-observed`、`s6-27-provider-timeout`
- S6-28 · `s6-28-observed`、`s6-28-duplicate`
- S6-29 · `s6-29-observed`、`s6-29-grant`
- S6-30 · `s6-30-observed`
- S6-31 · `s6-31-depth-and-page`
- S6-32 · `s6-32-observed`
- S6-33 · `s6-33-observed`

### Stage 6.1 开放回归

- S61-B05 · 真实历史与证据高亮、清除操作已有取证。还缺在 SSE 更新窗口内连续切换两个证据版本、保留选择并恢复全图的成组原始证据。
- S61-R03 · 原样110项、类型化36项、银行、恢复与迟到Action已实跑。仍有历史冻结独立窗口和验证关联缺足够证据。
- S61-G03 · 原 Stage 6.1 负责人签认的 SHA 与全文保持。Stage 7 改动后的新工作台需要本轮负责人 S7-25 亲自验收。

原第六阶段 Stage Gate 的实际历史结果保持 BLOCKED、退出码 2、nextStageAllowed=false。Stage 7 按 V4.0 独立验收与负责人准入机制出具本报告。 [原门禁报告字节副本](target/historical-stage6-original-gate.json)

## 实际业务复核

- **7A 自然语言与目标证明。** 实际 Chromium 从原场景页生成草案、核对原文和对象，验证澄清、确认、冻结和高级兼容。路径纯研判无额外成功判据。设备问题未预先指定 D。通过本地实际查询和证明发现合法替代资源。更名与更换 ID、移除关系、不可用、未知、多个／无候选、反向、禁用、无权限、截断和普通关联查询分别对照。 [浏览器](target/browser-language/judgements.json) · [替代发现](target/product/objective/positive.json) · [负例](target/product/replacement-controls/reverse-cases.json)
- **7A 指标。** 从三条固定记录独立复算 COUNT=3、SUM=12、AVG=4、MAX=6、RATIO=2。币种分开、缺失为 UNKNOWN、零分母为 UNDEFINED，导入贡献与 Action 贡献分别观察。SQLite 银行和传播数据做了额外独立复算。 [固定输入复算](target/metric-independent-recompute.json) · [实际状态复算](target/independent-four-reconciliation.json)
- **7B 设备方案。** 实际确认授权方案，从同一 T1/v3 分支到 T3。干预支启用替代设备，流程 C 恢复。对照支 C 仍停机。A/B 原故障保留，E 保持原状态。双 JVM 使用同一 SQLite，唯一 ENABLE_RESERVE 收据和续跑状态相符。旧引擎 NO_CONDITIONS 与本次独立业务效果分别核对。 [原始设备记录](target/product/four/device-7b.json) · [双图](target/device-comparison-live-click/01-live-double-graph.json)
- **7B 传播方案。** 不干预、控制 A、控制 B 的实际受影响对象为 4、1、4。控制 A 减少 3 个、改善 75%，对照与控制 B 并列。实际事件支持替代传播路径。排名限本次方案集合，失败、未执行与不可比方案单独展示。 [传播账本](target/product/four/propagation-7b.json) · [可比性对照](target/product/comparison/comparison-controls.json)
- **7D 四景业务报告。** 设备报告包含恢复和剩余故障。传播报告按实际账本解释路径、名次及分母。信息路径实际最优计数 2 人，返回两条并列路径，并展示查询范围和限制。银行报告按 CNY 0.01 与 USD 2.25 分别显示，同币种资金分别守恒。四景的业务／技术视角、证据定位和运行绑定均在实际 1440×900、1920×1080 Chromium 验证。 [报告原始 HTTP](target/product/four/business-reports.json) · [1440×900](target/four-1440/judgements.json) · [1920×1080](target/four-1920/judgements.json)
- **权限和历史。** 真服务授权前后读取、跨运行、历史快照、SSE、回放及无写入经 API 和 SQLite 对账。S7-23 的实浏览器旧响应在完成撤权后的交付窗口尚缺可靠的同页面 DOM 断言，仍为 BLOCKED。 [权限对账](target/product/authorization/report-authorization.json) · [原迟到窗口](target/report-authority-controlled/judgements.json)

## 逐项判定

| 冻结 ID | 状态 | 本轮结果 | 入口 |
| --- | --- | --- | --- |
| G-01 | PASSED | 指定候选独立检出，基线和冻结均是祖先，仓外批准原件与登记摘要一致。候选至交接只涉及 6 个交接与进度文件。阶段6、6.1的正式准入已核对。 | [首份证据](target/input-audit.json) |
| G-02 | PASSED | 源差异、实施范围及命令与 7A、7B、7D 对齐。7C 延期，真实外部 LLM／MCP 本轮调用 0。 | [首份证据](target/source-scope.txt) |
| G-03 | PASSED | 架构脚本实际退出0。原 JDK21、Spring Boot、AgentScope、CEL、Flyway、SQLite、Vue3 及模块依赖保持。 | [首份证据](target/architecture.json) |
| G-04 | PASSED | 审查了基线到候选的测试差异。新场景设计了负例和边界。原样110及类型化36均实跑通过。 | [首份证据](target/test-diff.patch) |
| G-05 | PASSED | JDK21 Maven verify 退出0。全量238项，失败、错误和跳过均0。 | [首份证据](target/maven-verify.json) |
| G-06 | PASSED | 按候选 packageManager 使用 pnpm 11.25.0 和原锁文件离线安装，完整性与锁文件一致。129项测试和生产构建实跑退出0，旧浏览器入口实测。 | [首份证据](target/frontend-steps.json) |
| G-07 | PASSED | 未修改历史迁移，新增 V17/V18。实际后端测试从空库迁移，历史 SQLite 样例重开及旧运行读取，原有历史来源和状态保留。 | [首份证据](target/source-scope.txt) |
| G-08 | PASSED | 旧场景 HTTP 原样调用，基线与候选的兼容投影无差异。旧浏览器入口、错误响应及历史 SSE 继续可用。 | [首份证据](target/legacy-compare/commands.json) |
| G-09 | PASSED | 本地 AgentScope/MCP 的工具协议实际经过候选。有／无授权、查询范围和目标证明对照，跨运行状态保留，密钥配置未入报告。 | [首份证据](target/product/objective/protocol-operations.json) |
| G-10 | PASSED | 实际授权提交、旧版本／重复／越权拒绝、SQLite 跨 JVM 态、历史查询净零写入，以收据和事件逐项核对。 | [首份证据](target/independent-four-reconciliation.json) |
| G-11 | BLOCKED | 银行、路径、人工干预、分支、恢复和 SSE 已有候选实跑。按原冻结映射仍有历史关联或变体未取得充足证据。 | [首份证据](target/maven-verify.log) |
| G-12 | PASSED | Spotless 退出0。抽查新增 Java、迁移、界面文案，双语及异常恢复经实际 Chromium 验证。 | [首份证据](target/spotless.json) |
| G-13 | PASSED | 冻结、回退基线、登记与工作树身份可追溯。候选与交接差异和独立证据索引保存在本轮。 | [首份证据](target/input-audit.json) |
| S7-01 | PASSED | 旧 CEL/Outcome 与文字证明独立。原样的成功、失败、错误、无条件控制，与无条件设备两支的实际 Outcome 交叉核对。 | [首份证据](target/original-junit/TEST-com.trs.studio.ReviewerStage3EvaluationTest.xml) |
| S7-02 | PASSED | SQLite 独立按币种及最小货币单位对账。CNY 转 1 分，USD 转 225 个最小单位，两组资金分别守恒，实际 Action 收据可追溯。 | [首份证据](target/product/four/business-reports.json) |
| S7-03 | PASSED | 实际聚合和异常条件测试按定义核对数值、单位、缺失及表达式。金额保留十进制定点精度。 | [首份证据](target/junit/bootstart/TEST-com.trs.studio.Stage7MetricTest.xml) |
| S7-04 | PASSED | 导入与实际 Action 的版本、来源及收据分别记录。原场景拒绝覆盖 SIMULATED，潜在关联没有计作传播。 | [首份证据](target/typed-proof-current/state.json) |
| S7-05 | PASSED | 真实共同切点设备双支的唯一收据、状态和因果关系已对账。流程C恢复与切点存量影响分开，报告带评价范围及适用限制。 | [首份证据](target/product/four/device-7b.json) |
| S7-06 | PASSED | 真业务双支对比，另构造知识、权限、规则和时点对照。不可比结果不返回无依据改善量。旧无条件不代表成功。 | [首份证据](target/product/comparison/comparison-controls.json) |
| S7-07 | PASSED | 冻结评价时点、运行状态、未处理事件和中止／不足覆盖由实际队列、停止恢复和业务报告测试核对。 | [首份证据](target/product/four/propagation-7b.json) |
| S7-08 | PASSED | 真实传播对照及回放保留确定性状态和账本。历史读取前后事件、Action 及模型/Provider 调用对照为零副作用。没有声称真实外部模型可复现。 | [首份证据](target/product/four/propagation-7b.json) |
| S7-09 | PASSED | 实际冻结指标、旧定义与历史快照在候选测试和真实双 JVM 同库重开后可读，原记录保留。 | [首份证据](target/junit/bootstart/TEST-com.trs.studio.Stage7EvaluationIntegrationTest.xml) |
| S7-10 | PASSED | 真实路径研判无需业务成功判据，实际查询的 ObjectiveProof、起止域、深度与范围核对。旧 CEL 结果和未知指标分别处理。 | [首份证据](target/browser-language/judgements.json) |
| S7-11 | PASSED | 实际共享切点方案与权限／覆盖／规则／目标／时点不一致对照。指标按原始快照独立复算，错误比较不产生可比改善。 | [首份证据](target/product/comparison/comparison-controls.json) |
| S7-12 | PASSED | 独立核查受控批准及零外部成本与调用。真实本地 AgentScope 和本地 MCP 协议可核对。报告标明模型及样本限制。 | [首份证据](target/input-audit.json) |
| S7-13 | PASSED | 保留普通结束、未知、缺数据、失败及不可比结果，不把运行结束或 NO_CONDITIONS 当作事实上的目标通过。确定性报告不声称遍历未验证方案。 | [首份证据](target/product/four/business-reports.json) |
| S7-14 | PASSED | 实际 Chromium 建立自然语言草案，原文、设备绑定、路径纯研判、澄清、版本确认及高级入口实测。同名、无模型、错误输出及权限不足有真实负例。 | [首份证据](target/browser-language/judgements.json) |
| S7-15 | PASSED | 独立复算 COUNT/SUM/AVG/MAX/RATIO、币种及舍入。实际 JUnit 覆盖缺失、零分母、修订和表达式范围限制，旧 CEL 对照保持。 | [首份证据](target/metric-independent-recompute.json) |
| S7-16 | PASSED | 实际传播事件、受影响对象和最终状态分开复算。JUnit 验证同 tick、时长、未达评价点以及导入与 Action 分离。 | [首份证据](target/independent-four-reconciliation.json) |
| S7-17 | PASSED | 真实共同历史切点和评价 T3，按实际定义、权限、知识与时点比较，独立计算差值与分母，零基线和不相容对照保留。 | [首份证据](target/independent-four-reconciliation.json) |
| S7-18 | PASSED | 用户未指定D的研判先返回候选，再经实际确认和授权操作形成 T1/v3 双支。T3 时 C 恢复／仍停机，A/B 保持故障、E不变，唯一收据与 JVM 重启后账本一致。 | [首份证据](target/product/objective/positive.json) |
| S7-19 | PASSED | 不干预、控制A、控制B各实际运行。复算影响 4、1、4，减少3个，改善75%，名次1、并列2。未执行与失败不参与排名，无法推出全局最优。 | [首份证据](target/product/four/propagation-7b.json) |
| S7-20 | PASSED | 原事件、因果引用、快照和收据对账。提案和事实、替代路径和结构可达性、拒绝／已执行有清楚区分，跨分支及未知情况经独立反向验证。 | [首份证据](target/product/four/business-reports.json) |
| S7-21 | PASSED | 四景通过同一报告机制并在两个实际视口验证。按 SQLite、事件和收据逐项复算。设备残存故障、传播因果及并列、信息路径2人两条并列、银行币种和金额均匹配。 | [首份证据](target/product/four/business-reports.json) |
| S7-22 | PASSED | 候选实际采用确定性报告模板。多景、错误、未知、不可比及无副作用均核对。可选模型报告表达未启用，本轮不增加真实外部调用。 | [首份证据](target/product/four/business-reports.json) |
| S7-23 | BLOCKED | 真实 HTTP/SSE、历史父子运行、兄弟分支及授权撤销前后 SQLite 状态已核对。还须验证带原授权内容的实际网络响应迟到交付后的 DOM。 | [首份证据](target/product/authorization/report-authorization.json) |
| S7-24 | PASSED | 两个实际 Chromium 视口提供网络、DOM、截图与服务器对账。三种工作台视图、旧 Studio 路由、键盘、双语、报告/技术定位和异常恢复均操作。 | [首份证据](target/four-1440/judgements.json) |
| S7-25 | BLOCKED | 已提供候选四景、双视口、真实运行直达和操作说明。负责人尚未提交签认。 | [确认材料](owner-confirmation/README.md) |
| S7-C01 | NOT_APPLICABLE | 负责人原开工批准确认7C延期。本项不适用。 | [首份证据](target/input-audit.json) |
| S7-C02 | NOT_APPLICABLE | 负责人原开工批准确认7C延期。本项不适用。 | [首份证据](target/input-audit.json) |
| S7-C03 | NOT_APPLICABLE | 负责人原开工批准确认7C延期。本项不适用。 | [首份证据](target/input-audit.json) |
| S7-C04 | NOT_APPLICABLE | 负责人原开工批准确认7C延期。本项不适用。 | [首份证据](target/input-audit.json) |
| S7-C05 | NOT_APPLICABLE | 负责人原开工批准确认7C延期。本项不适用。 | [首份证据](target/input-audit.json) |
| S7-C06 | NOT_APPLICABLE | 负责人原开工批准确认7C延期。本项不适用。 | [首份证据](target/input-audit.json) |

## 负责人确认及准入

负责人的 S7-25 操作包包括实际本地服务直达链接、四景双视口截图、历史及证据定位、自然语言入口与验证方案，以及七个业务确认问题。审批状态仍待负责人本人签认。当前另有技术证据阻塞，整体结论保持 BLOCKED。 [负责人材料](owner-confirmation/README.md)

候选业务代码、测试、冻结文件及可信门禁保持原样。记录仅落在本轮独立验收目录，未执行准入、合并、推送或后续阶段开发。 [逐项结果](result.json) · [缺陷与阻塞](defects.json) · [原始证据索引](evidence-index.json)
