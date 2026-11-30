# 第六阶段门禁适配实施报告

状态为门禁适配完成，待独立验证。依据 [获批方案 1.1](gate-adaptation-plan.md) 及 [实际批准记录](gate-adaptation-approval.json)。本报告记录开发自测。独立验收会话使用 [独立验证登记](gate-adaptation-verification.md)。

## 实现与设计变更

| 文件 | 交付 |
| --- | --- |
| `scripts/acceptance/stage_gate.py` | 阶段6专用入口保留现有冻结、候选登记、审批时序、证据摘要、审查记录及报告决策。阶段1～5继续走原评估分支。 |
| `scripts/acceptance/stage6_gate.py`、`stage6_verifications.json` | 核对获批基础设施版本、命令规格、前置1～5、专项、累计回归及关闭缺陷的证据覆盖。按条件独立校验 S6-C01 与 S6-C02。 |
| `scripts/acceptance/capture_stage6.py` | 校验隔离源码和夹具，独立执行获批命令。采集实际参数、日志、退出码、构建及服务身份。验证浏览器连接、前端实际响应和真实 JVM 重启。 |
| `scripts/acceptance/test_stage6_gate.py`、`test_stage6_capture.py` | 门禁正反向测试和采集生命周期测试。原 `test_stage_gate.py` 及其 37 项断言保留。 |
| `scripts/acceptance/stage6_infra_smoke.py` | 独立 Git、编译、真实 Chromium、Java 和 SQLite 组成的基础设施样例。以专用目录发布带 `mode=infrastructure` 的报告，`nextStageAllowed=false`。 |

与方案 1.0 相比，阶段6策略和验证注册从既有门禁分出，便于固定规则版本和历史兼容检查。新版对同一检查 ID 合并各阶段原有命令义务。缺陷回归用独立 ID 继承原检查义务，阶段5的审核结论和证据不能代替新候选的实际回归。阶段5的历史适用性记录保留。未来阶段6清单对真实服务的适用性分别审批，从阶段6自己的决定派生对应命令。

## 独立使用与版本绑定

阶段6未来的 `execution.infrastructure` 采用 `{schemaVersion, commit, files}`。完整 Git SHA 来自负责人批准的基础设施版本，`files` 用仓库相对路径映射精确 Git blob SHA-256。保护范围以 `stage6_gate.PROTECTED_FILES` 为准，覆盖门禁入口、阶段6规则、注册规格、采集器、测试及样例。批准草案与冻结清单的 `execution` 一致。候选、基线的受保护文件都要匹配原哈希，获批基础设施提交还必须是基线祖先。

独立 Reviewer 从批准记录取得 SHA 和文件摘要，先核对 Git 对象和外部导出目录内实际文件，再从这个独立目录执行门禁或采集。使用 `git show <获批SHA>:<仓库相对路径>`，以二进制方式逐文件保存标准输出并核对 SHA-256。Windows 上的 `git archive` 或文本重定向可能转换换行。门禁再次核对运行中的工具、批准提交、基线与候选。阶段6入口命令为：

```text
python -B <获批工具目录>/stage_gate.py --stage 6 --attempt <轮次> --repo <候选仓库> --trusted-infrastructure-sha <获批基础设施完整SHA>
```

未来清单的每个具名验证项使用 `capture` 登记完整 argv、相对 cwd、夹具路径及 SHA-256、输出种类与相对路径。需要测试报告时另登记 JUnit suite 和实际用例，CLI 需要的运行产物在 `runtime` 中登记构建入口、运行模板、探测端点和运行周期。已有 Maven 输出可用 `checkoutOutputs` 按获批路径采集，采集前要求路径无旧报告。相应 `checks[].assertions` 将检查、命令和结果断言绑定。

采集请求携带当前会话身份、当次随机 `runId`、候选与实际源版本、验证 ID、目标版本及冻结的 `definition`。比较类另绑定基线隔离检出。运行目录按命令单独创建并保存在源码之外：

```text
python -B <获批工具目录>/capture_stage6.py --repo <隔离源码目录> --request <当次命令请求.json> --output <全新证据目录> --tool java=<本机JDK>
```

受管服务使用环回地址。采集器对 Java 检查实际包路径、监听 PID、启动参数和隔离 SQLite。恢复检查使用两次 JVM 启动、同一文件系统数据库身份及应用状态证据。前端核对被实际服务返回的 `index.html` 与构建文件摘要，浏览器通过 DevTools 版本和监听进程认领。日志、截图、原始断言及网络/状态轨迹与当次执行绑定。哈希与执行身份支持证据完整性检查，独立 Reviewer 仍须审查试验断言和业务效果。启动参数中的凭证由测试环境持有并使用环境引用。

启动与监听探测在 Windows 使用 `netstat`，在 Linux 读取 `/proc`。本次实测平台为 Windows 11。独立阶段6业务验收时，保留采集时的隔离源码、构建与运行证据到最终核验结束。

## 实际自测与证据

环境为 Windows 11、Python 3.12.7、JDK 21.0.8、Maven 3.9.16、Node 24.22.1、pnpm 11.25.0。以下原始日志和摘要见 [开发自测证据索引](gate-adaptation-evidence-index.json)。

| 实际命令或核验 | 退出码与结果 |
| --- | --- |
| 编写新增测试后先运行 `python -B -m unittest discover -s scripts/acceptance -p 'test_stage6*.py'` | 初次为 1，两个测试模块所需的适配模块尚未实现 |
| `python -B -m unittest discover -s scripts/acceptance -p test_stage_gate.py` | 0，原 37 项通过 |
| `python -B -m unittest discover -s scripts/acceptance -p 'test_stage*.py'` | 0，53 项通过，含原测试、阶段5架构检查及新增 15 项 |
| `mvn -B test`（`backend`） | 0，175 项通过，0 失败、错误或跳过 |
| `pnpm test`（`frontend`） | 0，86 项通过 |
| `pnpm build --outDir <隔离输出>`（`frontend`） | 0，类型检查和生产构建通过，Vite 保留 Comparison 分块体积提示 |
| `python -B scripts/acceptance/stage6_infra_smoke.py --output <隔离目录> --java <JDK> --node <Node> --chrome <Chrome> --sqlite-jar <SQLite驱动>` | 0，真实 Chrome 与 JVM/SQLite 样例通过最小证据链，拒绝旧产物、错误监听身份、替换数据库及把样例用于正式门禁 |
| 在原报告标注的检出提交建立五个本地隔离副本，按原字节恢复冻结文件和评审记录并调用 `stage_gate.evaluate` | 0，阶段1～5的通过计数分别为 31、46、60、79、100，证据数 136、170、205、270、456。候选、冻结清单、评审正文和索引摘要全部与原报告一致 |

真实浏览器样例由 Chrome 从独立前端构建目录加载页面，页面读取受管 Java 后端的状态并显示持久记录数。采集保存截图、HTTP 探测和实际浏览器断言。恢复样例启动两个连续 JVM，读取同一 SQLite 中先后为 1 和 2 的记录数，并校验进程和文件身份。两个样例使用临时 Git 候选和合成数据。正式 6A、6B、6C 的业务夹具、浏览器完整 SSE 流程及条件项的真实服务测试将在各自获批后交付。

## 待核验

- 项目负责人安排独立会话复核运行工具、原有和新增断言、临时目录证据链及历史冻结字节一致性。核心业务专项仍按未来批准的验收清单执行。
- 历史重放依赖本机可读原证据，仓库保留摘要与开发自测摘要。独立环境需要按历史归档或可用的原证据重新取得输入。
- 已实测 Windows。Linux 的监听探测为 `/proc` 路径，需要相应独立运行验证后再声明跨平台通过。

## 第一次独立验证缺陷修复

第一次独立验证对 `52b55444f9ae9874614b3f9d710200a2c764b85b` 的结论为 FAILED。修复以新候选待第二次独立验证，缺陷状态由独立 Reviewer 复核。[第一次独立验证原报告](gate-adaptation-verification.md) · [修复报告](repair-01/report.md) · [修复轮次证据](repair-01/evidence-index.json)
