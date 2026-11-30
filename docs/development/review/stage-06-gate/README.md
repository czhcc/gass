# 第六阶段 Stage Gate 专项架构评审

第二次独立验证结论为 FAILED。`S6-GATE-INFRA-001`（证据充分性，MAJOR）保持开放。两轮已记录的通过与拒绝结果见下表。当前工作处于专项架构评审准备阶段。

| 记录 | 候选完整 SHA | 正式验证记录 |
| --- | --- | --- |
| 第一次 | `52b55444f9ae9874614b3f9d710200a2c764b85b` | [报告](../../acceptance/stage-06/gate-adaptation-verification.md) · [证据索引](../../acceptance/stage-06/gate-adaptation-evidence-index.json) |
| 第二次 | `e76a4f2a25e6d256308fbdaecd0162fe75872fd9` | [报告](../../acceptance/stage-06/gate-verification-02/review.md) · [证据索引的评审副本](../../acceptance/stage-06/gate-verification-02/evidence-index.json) |

评审分支 `review/stage-06-gate` 从第二次失败候选直接创建。该候选是源码行号和复现的基准。工作区已有第二次验证报告和进度记录，使用独立的本地克隆整理评审分支。评审提交包含第二次报告、索引评审副本及本目录的材料。

## 核查入口

- [证据验证架构、源码行号和缺陷边界](evidence-validation-review.md)
- [开发实施指南 V3.0](../../../GASS_AI开发实施指南.md#110-开工准备与门禁适配) · [独立验收指南 V3.0](../../../GASS_AI独立验收指南.md#90-开工前验收基础设施冻结和证据)
- [获批适配方案 1.1](../../acceptance/stage-06/gate-adaptation-plan.md) · [批准记录](../../acceptance/stage-06/gate-adaptation-approval.json) · [实施报告](../../acceptance/stage-06/gate-adaptation-report.md) · [第一次修复报告](../../acceptance/stage-06/repair-01/report.md)
- [归档索引](archive-index.json) · [独立夹具](fixtures/) · [关键原始证据](evidence/)

归档前按正式索引核对过第一轮 274 份和第二轮 499 份原始证据。归档索引按轮次和原始证据 ID 对应原路径、原 SHA-256、评审副本路径及 SHA-256。路径脱敏仅作用于评审副本的工作区路径、临时目录和可执行文件定位。第一轮原样夹具的 Chrome、SQLite JDBC 路径从本地常量转为运行环境变量，第二轮需要本地路径的夹具同样处理。原判断、断言、反例数据及启动参数保留。归档中的脱敏元数据保留原运行的摘要引用，复跑时会生成新的完整索引和报告。

归档保留了第一轮正式记录。该既有索引包含五条仓库根路径，路径中没有个人账户目录。第二轮原始报告逐字节保留，第二轮索引评审副本中的原采集目录使用占位符。原始第二轮材料仍保存在原工作区。

## 复现

在拥有两个候选及前五阶段 Git 历史的评审分支检出目录执行。独立验收记录的平台为 Windows 11，Python 3.12.7、JDK 21.0.8、Node 24.22.1、Chrome 158.0.8127.38 和 SQLite JDBC 3.53.4.0。请准备 Git，JDK 的 `java` 和同目录 `javac`，以及本地 Chrome、Node 和 SQLite JDBC JAR。累计回归占位反例只需要 Git 和带 `sqlite3` 的 Python。独立验证的产品回归另用了 Maven 3.9.16 与 pnpm 11.25.0。

```powershell
$replay = 'docs/development/review/stage-06-gate/reproduce.py'
$tools = @('--java', '<JDK21>/bin/java.exe',
           '--node', '<Node 24 可执行文件>',
           '--chrome', '<Chrome 可执行文件>',
           '--sqlite-jar', '<sqlite-jdbc-3.53.4.0.jar>')
python -B $replay --case all --output backend/target/stage06-review-replay @tools
```

替换本机路径，使用全新的输出目录。脚本逐文件读取候选 Git blob，执行归档夹具，保留真实命令日志。可把 `all` 换成下表中的单项。每次执行选择不同的输出目录。

| `--case` | 原独立验证入口及预期观察 |
| --- | --- |
| `first` | `independent_runtime.py run` → `evidence_negatives.py run` → `conditional_mock_controls.py run`。第一轮候选错误接受总体 FAILED、无 HTTP/SSE、无 JVM 故障及状态、普通 HTTP 冒充 LLM 和 MCP 共五个负例。 |
| `positive` | `cli_new_sample.py run`。第二轮候选的真实 CLI 退出 0。完整样例冻结包含四个检查、三条实际命令和 23 份绑定证据，`executionMode=infrastructure`、`nextStageAllowed=false`。样例另含 15 个 CLI 拒绝对照。 |
| `repaired` | 执行首轮及正向样例，然后执行 `repaired_controls.py run`。首轮五个反例及四个追加对照被第二轮候选拒绝。 |
| `browser` | `boundary_cli.py run`。冻结两个必须独立执行的场景，观察到一次导航和一对 HTTP/SSE。候选错误接受，样例 CLI 退出 0。 |
| `regression` | `regression_trace_boundary.py run`。两次真实测试均通过，正例写状态 JSON，反例写非 JSON 占位文本。命令门禁错误地接受双份证据。 |

首轮及第二轮原独立 Chrome 夹具为本机 DevTools 启动增加 `--no-sandbox` 和 `--disable-extensions`。前者停用 Chromium 进程沙箱，后者停用扩展。夹具使用隔离运行目录、全新浏览器 profile、回环服务和合成数据；这些参数只用于该运行环境，冻结证据中的请求、场景、断言及候选门禁源码保持原判定条件。

原样对照中，`--case browser` 和 `--case regression` 的运行器退出 0 表示成功复现评审发现的误通过。对应门禁输出与预期分别见 [浏览器反例](evidence/round-02/review/boundary-two-cases.json) 和 [状态轨迹反例](evidence/round-02/review/regression-trace-boundary.json)。

## 已执行的独立回归

第二轮验证执行了 `python -B -m unittest discover -s scripts/acceptance -p "test_stage*.py"`（62 项）、Maven 全量（175 项）、`mvn -pl app,bootstart spotless:check`、Vitest 全量（86 项）、生产构建、架构检查及历史门禁重放。第二轮样例 CLI 仅用于基础设施，正式入口拒绝样例输入。原执行命令记录及退出码可从第二轮报告的证据索引定位。[第二轮报告](../../acceptance/stage-06/gate-verification-02/review.md)

归档后以本目录的 `reproduce.py --case all` 复跑，五个原误通过、第二轮重验、隔离 CLI 正例及两个新误通过结果均与对应独立记录一致。另复核运行门禁 62 项、后端 175 项、前端 86 项及前端生产构建。
