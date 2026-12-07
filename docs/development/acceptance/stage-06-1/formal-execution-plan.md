# Stage 6.1 第一次正式独立验收执行计划

## 验收输入

- 正式业务基线 `be4600154e0345b4a0545a147429518c673cb845`。冻结提交 `5b532ef74c51c478435abddbc90bed56f98becd8`。[基线登记](baseline.json)
- [开工批准](owner-approval.json)及其仓库外独立来源 `stage-06-1/owner-approval.json` 的实际 SHA-256 为 `ee6a150619d9029fad84cc5cf48f790dc5e08763bd2a83a2ace39184f276ca71`。独立 Session 由负责人提供原件或已登记受控目录，并独立核对。
- [冻结清单](check-manifest.json) SHA-256 为 `986d61673928e8072f85e8501c7bb35d0330999226a7a39f41fa718bc34c7c97`，沿用 27 项适用必验及其独立场景输入、预期、最低证据和通过标准。[历史映射](cumulative-regression-map.json)保留 154 项、151 项适用、3 项原不适用、358 条关联及 65 个变体。
- [6.1B 补充批准](6.1b/owner-supplement.json)、[6.1C 补充批准](6.1c/owner-supplement.json)和[最终界面确认](owner-final-ui-review.json)。新增状态展示、差异摘要及面板体验沿用原冻结业务标准。
- 独立 Session 使用 [candidate.json](candidate.json) 的实际完整 SHA，独立检出、确认工作树干净，并记录 Java、Maven、Node、pnpm、Chromium 版本、视口、端口和隔离数据库身份。开发截图及结果是复跑参照，正式结论取当前候选在独立环境实际生成的证据。

## 命令与夹具

以下命令在候选检出内执行。尖括号是独立环境的实际路径。首次安装使用候选锁文件及独立依赖目录，允许经核验的离线缓存。各运行使用独立输出目录，临时服务只接受本地访问。

| 标识 | 实际命令或执行入口 |
| --- | --- |
| GIT | `git rev-parse HEAD`、`git status --porcelain`、`git merge-base --is-ancestor <baseline> HEAD`、`git diff --name-status <baseline> HEAD`。用 `git show <ref>:<path>` 的原始字节校验基线、指南、设计、原型、契约和报告索引摘要。 |
| ENGINE | 在 `backend` 用 JDK 21 执行 `mvn -B verify`，按实际环境添加离线设置。仓库根目录执行 `python -B docs/development/acceptance/stage-06/resolution-evidence/architecture.py`，用 `GASS_REVIEW_JDEPS` 指向同一 JDK 的 jdeps。保留完整 Surefire 清册、Spotless 及构建日志。 |
| FRONT | 在 `frontend` 依次执行 `pnpm install --frozen-lockfile`、`pnpm test --reporter=junit --outputFile=<报告>`、`pnpm build`。锁定安装使用缓存时加 `--offline`。保存安装、测试与构建退出码。 |
| GRAPH | 从 `backend` 执行 `mvn -B -pl bootstart -am -Dtest=Stage61GraphEvidenceTest,ObjectiveGraphQueryTest,KnowledgeRuntimeTest -Dsurefire.failIfNoSpecifiedTests=false test`。配合 PRODUCT 与浏览器，读取相应运行的 `events`、`replay` 和 `graph-evidence`，另构造冻结清单要求的限制、同名、禁用边及预算对照。 |
| PRODUCT | 首先构建候选 Jar 和生产前端。可从仓库根目录执行 `python -B docs/development/acceptance/stage-06-1/6.1c/fixtures/preview.py`，先设置实际 `JAVA_HOME` 及唯一 `GASS_61C_PREVIEW_RUN`。使用该归档夹具播种三种 AgentScope 研判和真实设备待审批运行，可独立从本次运行数据生成新的 Chromium 操作及证据。端口或路径因环境需要调整时，记录独立本地副本的差异及摘要。 |
| BROWSER | 使用真实 Chromium，在生产 Vue 页面操作 PRODUCT 的运行及 DEVICE 的设备对照。以 [6.1C 浏览器原驱动](6.1c/fixtures/)作为操作参考，按实际 DOM 标识调整选择器。最终优化版的待执行队列使用可展开按钮，手动查询候选与研判请求审批显示各自状态。路径、任务、历史及写操作的业务断言沿用冻结清单。保存原始 HTTP/SSE、DOM、截图、运行身份和必要持久化对账。 |
| DEVICE | `python -B review-fixtures/stage-06/device-closed-loop.py --java <java> --jar <candidate-jar> --output <独立目录> --extended`。优先按 [冻结设备输入](../stage-06/business-contract-precheck/device-scenario.json) 构造共同 T1/v3 切点、干预与不干预、纯 ECA、拒绝与过期对照。PRODUCT 的 Chromium 手工 Action 和本夹具的自动 Agent Action 原因可分别记录，业务对照及冻结条件保持。 |
| RECOVERY | 按 [6.1C JVM 驱动](6.1c/fixtures/restart-preview.py)及 [Chromium 操作](6.1c/fixtures/browser-jvm.ps1)在真实断线前将游标固定在同一页，退出第一 JVM，重开同一 SQLite，在同一 Chromium 页面确认授权及恢复重放。配合 `python -B review-fixtures/stage-06/device-resume-recovery.py --java <java> --jar <candidate-jar> --output <独立目录> --boundary committed-action`，并对不同恢复边界独立执行。 |
| EMPTY | `python -B review-fixtures/stage-06/empty-workbench-input.py --java <java> --jar <candidate-jar> --output <独立目录>`，在 BROWSER 打开实际 T0/v0 空图和历史快照，另用合法不存在的 run 深链及真实网络断开复跑负例。 |
| SAFETY | 按需运行 `review-fixtures/stage-06/grant-revocation.py`、`approval-recovery.py`、`bank-compatibility.py` 的 `--java <java> --jar <candidate-jar> --output <独立目录>`，配合 `Stage6BusinessBoundaryTest#aLateActionReachingTheServerWithACancelledLeaseCannotCommit` 和真实 HTTP 越权、失效版本、撤权、重试等对照。 |
| HISTORY | `python -B review-fixtures/stage-06/run-historical-proof.py --output <独立目录>`。设置 `GASS_STAGE6_JAVA`、`GASS_STAGE6_MAVEN`、必要时 `GASS_STAGE6_MAVEN_ARGS`、实际 `GASS_STAGE6_BROWSER` 和候选 `GASS_STAGE6_FRONTEND_DIST`，执行原样 110 和类型化 36。按既有迟到 Action 夹具及映射核对其他运行。 |

## 27 项专项执行映射

逐项按 [冻结清单](check-manifest.json)的 `checks[].id` 读取原验收标准和最低证据。下表只登记执行入口和重点证据。

| ID | 执行组合和证据 |
| --- | --- |
| S61-G01 | GIT。核对基线、阶段 6 准入、冻结顺序、仓库外批准、候选及本轮证据文件身份。 |
| S61-G02 | GIT + ENGINE。核对工作台范围、只读证据端点、数据保护、依赖及历史门禁文件。 |
| S61-A01 | PRODUCT + BROWSER。新旧菜单、带 run 深链、刷新、回退、中英文及实际 HTTP 运行 ID。 |
| S61-A02 | BROWSER。1440×900、1920×1080 两个 100% 缩放视口，首屏五区边界、画布可见面积、独立滚动及完整截图。 |
| S61-A03 | BROWSER。折叠与恢复两侧面板及时间线，键盘焦点、尺寸调整、图谱适配、窄屏、错误和图例。 |
| S61-A04 | FRONT + BROWSER + RECOVERY。延迟旧运行 A 响应后切换 B，与 REST/SSE、SQLite 的日志、收据、运行数及游标对账。 |
| S61-A05 | PRODUCT + DEVICE + BROWSER。实际单步、恢复、暂停、停止；对照重复单步及任务完成但规则仍待执行。 |
| S61-A06 | EMPTY + FRONT + BROWSER。T0/v0 身份与空图、真实历史读取、不存在运行与断线，核对零业务副作用。 |
| S61-A07 | RECOVERY + FRONT。正常重连、乱序与重复、旧游标和跨运行；双 JVM 同库场景保存进程、SSE、SQLite、历史游标与收据。 |
| S61-B01 | GRAPH + PRODUCT + BROWSER。真实路径事件与引用，F→A→C、人员计数 2、D 延伸、已记录参数与范围。 |
| S61-B02 | GRAPH + PRODUCT + BROWSER。独立枚举最短与并列排名，深度、预算、禁用边、截断及外部 UNKNOWN。 |
| S61-B03 | GRAPH + BROWSER。分别核验唯一边、启用和禁用平行边、同名不同 ID、历史关系缺失、精确或歧义降级。 |
| S61-B04 | GRAPH + PRODUCT + BROWSER。真实度数、介数和桥接候选及两跳子图；以独立小图数值和实际授权对象对账。 |
| S61-B05 | PRODUCT + DEVICE + BROWSER。全图、高亮、证据子图、清除；分别从结论、任务、时间线、对象和关系定位两个真实版本。 |
| S61-B06 | GRAPH + SAFETY + BROWSER。越权、跨运行、父未来、过期、撤权及缺失引用，核对 HTTP、界面与历史前后零写入。 |
| S61-C01 | DEVICE + BROWSER。各轨按实际时点和序号复算，过滤、范围、播放与速度、因果、排队工作和返回实时。 |
| S61-C02 | DEVICE + SAFETY + BROWSER。候选层、提供方、冲突及授权；审批、拒绝、过期、重复和撤权。保存同运行时钟、导入收据及未覆盖模拟属性证据。 |
| S61-C03 | DEVICE + SAFETY + FRONT + BROWSER。能力、真实角色、参数、预期版本和幂等键；合法提交、越权、旧版本、重复及迟到 Action。 |
| S61-C04 | DEVICE + GRAPH + BROWSER。历史只读与因果跳转，唯一显式的新运行 fork 写，前后原运行、父未来权限、模型调用及事件对账。 |
| S61-C05 | DEVICE + PRODUCT + BROWSER。共同 T1/v3 切点，T3 的 C、D、E、唯一业务效果、导入来源及纯 ECA 零模型/外查。 |
| S61-C06 | DEVICE + BROWSER。双图各自身份、版本、时点、真实属性、来源和评价；点击差异、同步/独立缩放及零写入。 |
| S61-C07 | DEVICE + BROWSER。不同知识基线、时点、规则/评价条件及无可比运行对照；保留当前状态比较和明确限制。 |
| S61-R01 | ENGINE + FRONT。完整工程回归、真实退出码和测试方法清册。 |
| S61-R02 | FRONT + BROWSER + RECOVERY。原 Studio 运行控制、历史和 SSE，以及原世界、Action、规则、模型、场景、演示入口回归。 |
| S61-R03 | HISTORY + SAFETY + DEVICE + BROWSER。使用完整历史映射登记本轮执行及允许引用，原样 110、类型化 36、阶段缺陷及受影响变体。 |
| S61-R04 | GIT + PRODUCT + DEVICE + SAFETY。核对 S5-C01、S6-C01、S6-C02 的既有不适用批准。实际本地 SDK、LLM Mock、MCP 协议及异常安全验证继续强制。 |
| S61-G03 | BROWSER + 负责人确认原件。复核正式候选的路径研判、实时审批、历史只读及双图比较；记录鼠标和键盘操作、四种首屏、两视口及负责人确认的代码树身份。 |

## 结果与边界

独立 Session 在 `attempt-01/` 写实际逐项结果、证据索引和缺陷清单。保留步骤时间、退出码、实际证据摘要及测试失败。遇到证据不足按指南报告 BLOCKED，并继续执行其他适用检查。正式准入由负责人依据独立结果和最终界面确认作出。

[阶段 6 结项](../../review/stage-06/closeout/README.md)保留修订双轨的正式结论，原自动 Stage Gate 为 BLOCKED、退出 2、`nextStageAllowed=false`。Stage 6.1 继续使用已批准的独立验收机制。比较仅展示各运行当前状态及其可比性限制，中心性为图算法推断，知识候选沿用产品过期规则。使用独立证据仓储保留临时结果，提交材料中只放经核对的合成数据、摘要和证据，隔离数据库及凭证留在测试环境。
