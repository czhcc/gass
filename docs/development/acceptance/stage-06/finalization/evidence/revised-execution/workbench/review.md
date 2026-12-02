# 第六阶段工作台六项待核对窗口独立复核

## 范围与环境

2026-12-02，复核准备提交 `e1d27b573bca2433759ffc185fa40a6e33bfda62`。对比 `f8ac9272541f02c22723c261842bef182a02de40`，后端、前端、验收工具及夹具 Git 内容一致。使用该提交独立构建的 GASS 后端、与其源码一致的生产前端、受保护采集工具、真实 Chrome 158.0.8127.38、JDK 21.0.8、Python 3.12.7、Node 24.22.1 和每批独立 SQLite。真实浏览器通过产品登录及受管代理操作，模型和数据源为批准范围内的确定性本地夹具。

本报告记录独立预验证。原 44 窗原始采集是工作树诊断，后续复现使用相同 Git 产品及工具；银行实时视图和 SSE 结束点实验仅改独立临时夹具。所有完整场景及门禁标准沿用原冻结业务定义。正式候选、第二层冻结和正式验收仍未执行。临时夹具、数据库及原始观测仅留在忽略目录。

## 两个空图窗口

| 冻结窗口 | 业务要求 | 实际结果 |
| --- | --- | --- |
| `s6-11-empty-and-domain-language` | empty-legacy 实际空图 `T0/v0`，空状态和业务界面语义符合原预期 | 必验未验证，未取得可由实际产品读取的合格空运行 |
| `s6-34-i18n-keyboard-and-errors` | 同一 empty-legacy 固定条件，真实可访问性、键盘和错误状态及无副作用 | 必验未验证，未取得合格空运行及相应空图浏览器证据 |

原业务输入把空图、零模型调用、零 provider 和零后续排程固定在 `T0/v0`。两个冻结浏览器窗口使用普通 `distinct` 文档边界和工作台路由，均未定义历史只读窗口例外。正式读取要求原生 SSE、同运行的实际 HTTP 状态及持久化事件、DOM 版本一致。冻结业务输入没有要求该空运行必须首次由当前版本新建。因此，只要能在真实产品中按普通窗口要求重新打开并证明真实历史来源，旧有空运行仍可作为可核验夹具。

通过当前后端 API 成功创建空世界，实际返回空实体和空关系。以该世界创建带空可见域的场景返回 HTTP 400 `Invalid agent visibility/budget`，零智能体返回 HTTP 400 `Requires 1 to 20 agents`，信息演示入口返回索引越界的 CEL HTTP 400。普通非空对照运行的实时状态及历史序号 0 均能读取；把已引用世界的实体清空返回 HTTP 400 `World update removes entities visible to an existing scenario`。正式业务基线 `5f516fb155353dcd02ff1ec3d6d8c4fca97e3f11` 的 WorldService 已有非空可见域约束，该规则可追溯至 `6c94950`。

排除浏览器 profile 后，登记已知合成隔离目录中的 113 个 SQLite 文件。96 个 GASS 数据库共有 408 个持久化运行和 316 个版本零快照，`simulation_run.state_json` 和 `simulation_snapshot` 中均无空实体且空关系。其余 17 个 SQLite 文件没有推演运行表。Git 跟踪的 2117 份可解析 JSON 等归档含 14895 个带运行、时间、版本的状态对象，未见空实体且空关系的运行。唯一不可解析的归档是门禁反例占位文字。数据库检索范围、逐路径计数和查询方式保存在 [isolated-sqlite-search.json](isolated-sqlite-search.json)。API 原始结果保存在 [empty-probe.json](empty-local/empty-probe.json)。

当前证据证明了开工前已存在的 API 限制，未发现新的生产回归或符合要求的历史资产。保留两个强制窗口，待取得真实合成空运行后执行。当前没有通过修改产品功能、插入占位实体、直接写入 SQLite 或更改冻结契约取得通过。

## 四个同会话差异窗

| 冻结窗口 | 首次 44 窗严格核对差异 | 真实复验和归因 |
| --- | --- | --- |
| `e2e-o-observed` | 有一次读取跨研判终态审计，另一次跨 T2 至 T3 的真实时钟推进 | 首次最小诊断中 REST 已全部对账，SSE 连续到 #131，SQLite 当时已持久化到 #140。DOM 当时亦停在 #131。让实际浏览器 EventSource 等待收到同一运行终局事件日志的实测末序列后，更正诊断通过。测试使用实际 `final.events.at(-1).sequence`，#140 是本次运行观测值。原生重连 `Last-Event-ID=3` 后连续读取 #4–140，与 SQLite 全部 137 个续流事件及 DOM 尾序列一致，终态 `T3/v6`。 |
| `s6-37-bank-one-cent-idempotency` | 浏览器停在选中的成功收据 #5 回放视图 `T0/v0`；真实余额提交为 #6，独立后态 `T0/v1` | 独立诊断从真实回放读得旧状态，显式点击真实“Show live state”后等到同一运行实时版本与游标，且事件数组未变化。严格验证通过。根因为夹具结束时未从合法历史视图切回该冻结窗口要求的实时视图。 |
| `s6-38-observed` | 真实读取跨同版本领取审计；未修改诊断复现跨 T2 至 T3 时钟点 | 最终同会话四窗的实际 REST、DOM、SSE 全部严格对账并通过。报告只包含工作台窗口，真实双 JVM 故障恢复需按其独立定义执行。 |
| `s6-27-unauthorized` | 实际读取跨过同版本的 `SUBTASK_COMPLETED/NO_EVIDENCE`，无查询结果、无收据 | 两次真实同会话复验均通过。独立未授权操作仍被产品拒绝，未出现导入、授权绕过或副作用。原 44 窗的同期差异保留。 |

## 可复核命令及原始材料

```powershell
git -c safe.directory=D:/myprog/idea_21/gass diff --name-only f8ac9272541f02c22723c261842bef182a02de40 HEAD -- backend frontend scripts review-fixtures
$target=(Resolve-Path backend/target).Path
$env:JAVA_HOME='<JAVA_HOME>'
$env:TEMP=$target
$env:TMP=$target
& D:/tools/miniconda3/python.exe -B "$target/revised-workbench-review/probe-empty.py" --java <JAVA_HOME>/bin/java.exe --jar "$target/bf3-exact-src/backend/bootstart/target/bootstart-0.0.1-SNAPSHOT.jar" --output "$target/revised-workbench-review/empty-local"
& D:/tools/miniconda3/python.exe -B "$target/revised-workbench-review/probe-isolated-sqlite.py"
$env:GASS_MANAGED_DEVICE='1'
$env:GASS_BROWSER_TOOL_DIR='bf3-exact-tools'
$env:GASS_BROWSER_DIAGNOSTIC_JAR='bf3-exact-src/backend/bootstart/target/bootstart-0.0.1-SNAPSHOT.jar'
$env:GASS_BROWSER_DIAGNOSTIC_REPO='rw-stock-src'
$env:GASS_BROWSER_BANK_LIVE_CHECK='0'
& D:/tools/miniconda3/python.exe -B "$target/bf3-browser-diagnostic.py" revised-workbench-review/four-windows-original e2e-o-observed s6-37-bank-one-cent-idempotency s6-38-observed s6-27-unauthorized
$env:GASS_BROWSER_DIAGNOSTIC_REPO='rw-live-src'
$env:GASS_BROWSER_BANK_LIVE_CHECK='1'
& D:/tools/miniconda3/python.exe -B "$target/bf3-browser-diagnostic.py" revised-workbench-review/four-windows-bank-visible e2e-o-observed s6-37-bank-one-cent-idempotency s6-38-observed s6-27-unauthorized
$env:GASS_BROWSER_WAIT_NATIVE_TAIL='1'
& D:/tools/miniconda3/python.exe -B "$target/bf3-browser-diagnostic.py" revised-workbench-review/four-windows-terminal-check e2e-o-observed s6-37-bank-one-cent-idempotency s6-38-observed s6-27-unauthorized
```

原样和银行最小修正四窗的浏览器驱动均实际退出 0。后置严格核对分别通过 1/4 和 3/4，两个诊断进程均退出 1。一次扩展等待的中间复现未通过，最新修正只对原冻结要求受管重连回放的 E2E-O 等待实际末序列。最终同会话四窗诊断 4/4，驱动和严格核对均退出 0。最终原始运行摘要为 `6555d4e0af48820579f5b1bfa4199034092ce80af468ed5771d4ef48ad48eecb`。独立复核使用受保护的 `verify_window` 和 `verify_rest_point` 按原始窗口次序及独立 SQLite 前后观察复算，保留全部请求。精确摘要、退出码及各窗变化保存在 [reconciliation.json](reconciliation.json)，续流对账保存在 [same-session-summary.json](same-session-summary.json)，仅用于临时夹具的差异和证据路径见 [browser-diagnostic.patch](browser-diagnostic.patch) 与 [evidence-index.json](evidence-index.json)。

结论为四项已取得同一浏览器会话的严格独立诊断证据，两项冻结空图窗口仍缺少真实执行证据。当前四窗诊断不能替代完整冻结工作台命令或正式候选复验。这次未修改任何跟踪夹具、产品、冻结条款或受保护文件。
