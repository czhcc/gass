# GASS Stage 6.1 第一次正式独立验收报告

**结论为 BLOCKED。暂不建议负责人批准专项正式准入。** 正式候选 27 项必验中，19 项通过，8 项阻塞。前六阶段累计回归仍有 S6-11、S6-34 两项证据未闭合。已实测的专项业务尚无确认的产品缺陷。

## 候选、冻结与批准

| 核验项 | 已核对值 |
| --- | --- |
| 正式候选 | `e8cc2eda2b0dcd930bee1f616e47a8a34075951f` |
| 开发基线 | `be4600154e0345b4a0545a147429518c673cb845` |
| 最终界面优化交付 | `cce014569acb674244051af8540f7921b326c92c` |
| 交接登记 | `8344abb649597e2be203ecac002f615a6be7936b` |
| 冻结提交 | `5b532ef74c51c478435abddbc90bed56f98becd8` |
| 冻结清单 SHA-256 | `986d61673928e8072f85e8501c7bb35d0330999226a7a39f41fa718bc34c7c97` |
| 仓库外开工批准原件 SHA-256 | `ee6a150619d9029fad84cc5cf48f790dc5e08763bd2a83a2ace39184f276ca71` |

独立检出的候选在执行前及复核时工作树干净。候选与 cce0145 的差异只有正式执行方案、交接完整性记录和负责人界面交接记录三份文档。产品代码、依赖和测试相同。核对了批准原件、冻结清单、指南、原型、先前阶段准入和原门禁历史报告的摘要及来源。[输入与环境](target/input-audit.json) · [Git 核验](target/historical-original/checkouts-and-diff.json) · [历史冻结及批准摘要](target/historical-original/authority-digests.json)

## 专项逐项结果

| ID | 结论 | 实际判断 | 核心证据 |
| --- | --- | --- | --- |
| S61-G01 | PASSED | 准确候选独立检出且工作树干净。开工批准独立原件、冻结正文、两份指南、原型与前置阶段修订准入按 Git 原始字节核验一致。 | [证据 1](target/input-audit.json)、[证据 2](target/historical-original/authority-digests.json) |
| S61-G02 | PASSED | 对照基线和最终优化提交，确认变更限于工作台及必要图谱证据读取服务，原验收脚本、归档夹具、外部适用性及后续阶段边界未变。 | [证据 1](target/source-diff-stat.txt)、[证据 2](target/historical-original/checkouts-and-diff.json) |
| S61-A01 | PASSED | 实际 Chromium 验证新旧菜单、运行深链、刷新和各原导航页面，服务端运行身份一致。中英文菜单能切换。 | [证据 1](target/browser-layout-empty-session/wide-shared-session-and-old-routes.json)、[证据 2](target/browser-layout-empty-session/wide-panels-and-language.json) |
| S61-A02 | PASSED | 1440×900、1920×1080 实测首屏五区可见，中央图面积最大，页面总高度等于视口。 | [证据 1](target/browser-layout-empty-session/layout-1440.json)、[证据 2](target/browser-layout-empty-session/layout-1440.png) |
| S61-A03 | BLOCKED | 已复核折叠恢复、中英文、图例、1024×768 窄屏、缩放及时间线与比较的键盘焦点。审批、干预及证据跳转的完整键盘路径尚缺逐步对照。 | [证据 1](target/browser-layout-empty-session/wide-panels-and-language.json)、[证据 2](target/browser-layout-empty-session/keyboard-collapse-timeline.json) |
| S61-A04 | BLOCKED | 同一运行的新旧入口及刷新前后状态、事件和计数保持一致。组件回归覆盖迟到消息。真实浏览器中旧订阅与撤权后的迟到响应尚缺完整对账。 | [证据 1](target/browser-layout-empty-session/wide-shared-session-and-old-routes.json)、[证据 2](target/recovery-actual/http-sse-raw.json) |
| S61-A05 | BLOCKED | 真实单步到达 T3/v0，界面和后端同时记录未满足目标，且终态控制停用。另一窗口观察到任务完成与待办并存。已跑服务端暂停及取消，尚缺可持续推进同一用例的继续、暂停、停止及重复单步幂等界面对账。 | [证据 1](target/history-and-compute-live/pure-run-control.json)、[证据 2](target/history-and-compute-live/http-sse-raw.json) |
| S61-A06 | PASSED | 独立创建只读空图并通过真实页面获得 T0/v0；不存在的运行请求返回 404，界面展示资源错误。真实断线连同恢复窗口复核，未观察到空图运行产生业务写入。 | [证据 1](target/browser-layout-empty-session/wide-empty-and-missing.json)、[证据 2](target/browser-layout-empty-session/wide-empty-and-missing.png) |
| S61-A07 | PASSED | 同一 Chromium 调试目标锁定历史游标，退出首个 JVM 后以第二个 PID 打开同一 SQLite，恢复并对账 SSE、事件与唯一 Action 收据。原乱序和重复传输对照在历史场景覆盖中另列。 | [证据 1](target/recovery-actual/identity.json)、[证据 2](target/recovery-actual/restart-crosscheck.json) |
| S61-B01 | PASSED | 真实 Agent 查询引用对应历史快照。F→A→C 与允许延伸、实际人员贡献计数 2、请求参数、授权范围和高亮均能从事件及页面追溯。 | [证据 1](target/analysis-candidate/08-path-ranking-regression.json)、[证据 2](target/analysis-candidate/08-path-ranking-regression.png) |
| S61-B02 | PASSED | 真实查询结果经独立复算。另从候选编译类执行冻结两条同优路径、limit=1、深度 1、指定终点和 18 节点预算对照。预算例观察 49,999 条候选路径及含起点 50,000 次访问上限，complete=false。保留外部 UNKNOWN 与局部目标界面证据。 | [证据 1](target/independent-graph-math-result.json)、[证据 2](target/analysis-candidate/08-path-ranking-regression.json) |
| S61-B03 | BLOCKED | 实际返回两条平行候选边并保留歧义，同名不同 ID 纳入冻结测试图，图谱证据回归通过。尚缺独立禁用第二条后仅精确一条、历史缺精确边身份两个真实版本的对照。 | [证据 1](target/analysis-candidate/08-path-ranking-regression.json)、[证据 2](target/independent-graph-math-result.json) |
| S61-B04 | PASSED | 以真实 graph_metrics 结果、独立度数与有向介数计算核对排名和桥接对象。实际切换指标改变呈现和定位。实际邻居及多跳子图的对象、关系、范围与分页分别核对。 | [证据 1](target/analysis-candidate/09-node-ranking-regression.json)、[证据 2](target/analysis-candidate/10-related-subgraph-regression.json) |
| S61-B05 | BLOCKED | 实际执行证据自动高亮、手动定位、子图、清除、时间线因果与回到原画布。冻结要求同一版本链内两个证据版本以及全部对象及关系检查器交叉定位，当前证据未覆盖整组。 | [证据 1](target/analysis-candidate/08-path-ranking-regression.json)、[证据 2](target/analysis-candidate/10-related-subgraph-regression.json) |
| S61-B06 | BLOCKED | 候选真实 HTTP 拒绝跨运行和错误版本；原断言覆盖伪造/父未来，真实权限撤销另有原始记录。缺少冻结整组证据负例在同一授权变化前后和浏览器上的零写入观测。 | [证据 1](target/independent-product/workbench/runs.json)、[证据 2](target/graph-focused.log) |
| S61-C01 | PASSED | 实际浏览器对账多轨时间线、事件逻辑时点、播放、速度、历史位置、筛选及返回实时；独立确认队列区和拖动区域，因果联动和控制区域保留。 | [证据 1](target/device-actual/04-history-and-fork.json)、[证据 2](target/device-actual/14-recorded-causality.json) |
| S61-C02 | PASSED | 真实候选覆盖层与已导入图隔离。审批保持 T1 并产生唯一进口收据，待执行规则不增加；审批后独立恢复原数据，拒绝、过期、撤权及保护模拟数据复核。 | [证据 1](target/device-actual/02-candidate-preview.json)、[证据 2](target/device-actual/03-approve-does-not-advance.json) |
| S61-C03 | PASSED | 实际工作台显示业务能力并提交授权 Action，版本与对象状态更新，唯一业务收据。原越权、过期、重复及旧 SDK 迟到 Action 的独立回归通过。 | [证据 1](target/device-actual/05-authorized-action.json)、[证据 2](target/independent-product/workbench/device-http-sqlite.json) |
| S61-C04 | PASSED | 同一历史窗口读取及播放不改变原运行；明确叉出新运行，关联两个 T1/v3 切点，跨 JVM 复核父未来数据和活跃租约隔离。 | [证据 1](target/history-and-compute-live/history-read-only-and-playback.json)、[证据 2](target/device-actual/04-history-and-fork.json) |
| S61-C05 | PASSED | 独立设备夹具实际驱动到同一 T1/v3 切点，T3 干预分支 C 恢复，未干预分支 C 仍停止，E 保持。纯 ECA 零模型/外查，导入、激活及业务收据对账。 | [证据 1](target/independent-product/device/device-observations.json)、[证据 2](target/independent-product/workbench/device-http-sqlite.json) |
| S61-C06 | PASSED | 实际两侧独立时点、运行、版本和评价，默认列出属性变化；真实关系差异能重现。定位与对比切换只读，记录了当前状态的可比性提示。 | [证据 1](target/device-actual/06-dual-branch-comparison.json)、[证据 2](target/browser-final-ux/final-compare-difference-positioning.json) |
| S61-C07 | PASSED | 不同知识基线和不同时点均在实际双图展示明确局限；空比较及同运行对照停用提交并说明选择条件。实际当前状态和 NO_CONDITIONS 保留原语义。 | [证据 1](target/device-actual/07-different-knowledge.json)、[证据 2](target/final-candidate-controls/final-different-knowledge-relation-diff.json) |
| S61-R01 | PASSED | 候选 Maven verify、Spotless、架构、冻结锁文件完整性检查安装、Vitest 及生产构建通过。变更审查核对了原断言的覆盖，使用同版本本地工件。 | [证据 1](target/maven-verify.json)、[证据 2](target/maven-verify.log) |
| S61-R02 | PASSED | 真实 Chromium 实跑原推演回放和旧产品入口，实际深链及共享运行状态对账。旧页面专用回归执行通过，该结果受历史细项 S61-R03 独立判定约束。 | [证据 1](target/legacy-chromium/commands.json)、[证据 2](target/legacy-compare/raw/candidate-browser.png) |
| S61-R03 | BLOCKED | 历史工程、原样和类型化执行通过。按冻结 154 项、358 条关联、65 个变体逐项对齐后仍有需补证的断言，详见累计结果。 | [证据 1](target/historical-original/original-junit.log)、[证据 2](target/typed-proof/assertions.json) |
| S61-R04 | PASSED | 核对三个原批准不适用，实际验证使用确定性 Mock、SDK 本地协议与本地只读 MCP。已复核权限/拒绝边界，没有连接外部真实服务。 | [证据 1](target/historical-original/authority-digests.json)、[证据 2](target/independent-product/device/device-observations.json) |
| S61-G03 | BLOCKED | 负责人原文和候选记录确认最终优化版本及正式交接。我复核并保存四个候选页面状态；目前的批准记录未逐项确认负责人完成四态实际视觉与交互确认。 | [证据 1](target/input-audit.json)、[证据 2](target/browser-layout-empty-session/layout-1440.png) |

[逐项结果](result.json)保存冻结输入、独立预期、命令记录、实际结果和原始证据摘要。 [缺陷及阻塞](defects.json)区分待补证项目和负责人确认。

## Chromium 与业务证据

| 实际候选窗口 | 复核要点 |
| --- | --- |
| [路径研判](visual/analysis-1440.png) | 真实查询和图谱授权。计数 2，证据与历史版本绑定。关键节点和多跳关联分别回查真实查询及快照。 |
| [待审批设备](visual/approval-1440.png) | T1/v2 时知识候选覆盖层独立。审批后仍为 T1，版本到 v3，待执行列表未因审批默认增加。 |
| [历史只读](visual/history-1440.png) | 同页区分实时位置和历史坐标。核对实际历史回放、真实 HTTP 方法、逻辑时点和原运行前后状态。 |
| [同切点双图](visual/comparison-1920.png) | 同一 T1/v3 分支点。T3 干预分支 v6，流程 C 运行。对照分支 v4，C 停止。E 不变。双侧保留 NO_CONDITIONS，并以实际属性及关系差异支持判断。 |
| [1024×768](visual/narrow-1024.png) | 冻结窄屏实际视口，工具栏、图、分析区与时间线均可访问。 |
| [恢复后同页](visual/recovered-same-page.png) | 同一 Chromium 页面、同一 SQLite、两个 JVM。历史游标保留，SSE 重连且已成功 Action 维持一份业务收据。 |

设备夹具使用确定性本地业务输入。另核对纯 ECA 的零模型及外部查询、元数据/SQLite 与持久事件、人工 Action 写入及唯一收据、不同知识基线和时点的可比性提示。真实服务构建与浏览器运行身份、HTTP/SSE、独立状态和图谱证据均分别归档。[设备状态及 SQLite](target/independent-product/workbench/device-http-sqlite.json) · [JVM、数据库及收据对账](target/recovery-actual/restart-crosscheck.json) · [原始网络轨迹](target/recovery-actual/http-sse-raw.json) · [候选构建摘要](target/candidate-build-binding.json)

最终界面优化专项另逐项记录 12 项核验。实际已核对通用业务状态、候选和证据图层、双图真实差异及定位、知识审批详情、队列与时间线、分支和旧页面。人工干预显示实际 Action 业务名称并完成真实提交，极长业务名称与参数的额外窄屏对照仍待补证。[界面专项逐项结果](result.json) · [实际 Action](target/device-actual/05-authorized-action.json) · [真实关系差异](target/final-candidate-controls/final-different-knowledge-relation-diff.json)

## 工程和累计回归

| 独立执行 | 结果 | 原始证据 |
| --- | --- | --- |
| JDK 21 后端 Maven verify | 220 项通过，失败、错误、跳过均为 0 | [Maven 命令及日志](target/maven-verify.json) · [输出](target/maven-verify.log) |
| Spotless 和依赖架构 | 均退出 0 | [Spotless](target/spotless.log) · [架构](target/architecture-retry.log) |
| 前端锁文件安装、Vitest、生产构建 | 三条命令退出 0，116 项通过，无跳过 | [实际命令](target/frontend-steps.json) · [JUnit](target/vitest.xml) · [构建](target/build.log) |
| 原样累计 JUnit | 110 项通过，失败、错误、跳过均为 0 | [完整原样日志](target/historical-original/original-junit.log) |
| 类型化历史证明 | 36 项通过，使用本次候选重新生成测量证据 | [JUnit](target/typed-proof/junit.xml) · [原始测量](target/typed-proof/measurements.json) |
| 独立迟到 Action | 原批准单项回归通过，服务端拒绝迟到提案 | [JUnit](target/historical-original/late-action.xml) |
| 原门禁工具回归 | 原 37 项及包含该套件的 111 项均通过 | [37 项日志](target/legacy-37.log) · [111 项日志](target/legacy-tool-regression.log) |
| 原样 HTTP 及权限 | 实跑基线与候选、HTTP 差异、SQLite 重开、并发、知识授权及请求恢复 | [HTTP 对照](target/legacy-compare/commands.json) · [授权 JUnit 断言](target/old-authority/assertions.json) · [请求测试](target/old-request/assertions.json) |

在隔离候选环境用获批夹具复跑，端口和 Windows 工具映射按本机环境配置。前端使用本地锁定缓存，开启完整性验证。历史夹具从归档来源绑定到候选，在用于执行的隔离副本中放置。记录了首次环境或旧脚本失败及复跑真实退出码。业务测试覆盖经源码与断言差异核对。真实外部 LLM 和业务 MCP 沿用原批准不适用条件；本地 SDK/Mock/MCP 流程实际运行。[工程差异](target/existing-test-diff.patch) · [执行环境](target/legacy-tool-versions-final.log)

| 冻结覆盖 | 已通过 | 阻塞 | 原批准不适用 |
| --- | ---: | ---: | ---: |
| 154 项历史检查 | 149 | 2 | 3 |
| 358 条验证关联 | 353 | 2 | 3 |
| 65 个变体 | 63 | 2 | 0 |

在候选上实际尝试 60 个历史浏览器窗口。首次有 34 个原执行退出 0。其余通过独立同源和状态核验、复跑，以及冻结设备场景的真实 Chromium、HTTP、SQLite 补证逐项复核。最终 57 个窗口取得充分证据，3 个仍缺证。S6-11 的旧浏览器入口缺对应工作流。S6-34 缺双语、键盘及错误完整观测，以及同一窗口切换与撤权后响应隔离原始对账。具体技术失败和候选已执行证据均保留。 [窗口级记录](historical-browser-coverage.json) · [累计逐项、关联及变体](cumulative-regression-coverage.json)

批准的唯一历史门禁关联引用 Stage 6 原诊断报告，结果为 BLOCKED、退出码 2、nextStageAllowed=false。Stage 6 原业务正式通过和准入记录继续有效。本专项依照单独批准的独立流程运行，保留原诊断及门禁代码。 [原门禁](target/historical-original/approved-stage6-gate-report.json)

## 准入意见与取证范围

负责人已确认最终优化版本并授权交接。验收记录尚缺负责人四态实际视觉及交互确认，以及上表的业务证据补齐。完成这些已冻结条款后再形成准入建议。候选代码、冻结标准和历史原件均按验收输入保全。

原样摘要已覆盖 1324 份候选及历史复核证据，沿用原 SHA-256 校验命令实测退出 0。索引路径相对本轮目录。原始数据和命令日志位于 `target/`，运行用的完整 SQLite 和凭证留在隔离现场。 [原始证据索引](evidence-index.json) · [完整性执行记录](evidence-integrity-check.json)
