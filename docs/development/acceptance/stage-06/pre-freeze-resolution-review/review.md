# GASS 第六阶段开工阻塞专项适配独立验证

**结论为 FAILED。候选 `82ac18503f4df0e7beedb76808ed97e727684538` 不具备成为新可信门禁版本的条件。** 真实 GASS 隔离正例通过，完整 Stage Gate CLI 退出 `0`，`nextStageAllowed=false`。两项应拒绝的产品证据输入也退出 `0`。这两项不符合已批准的 REST/SSE 对账要求。第六阶段正式开工继续阻塞。

## 验证对象及依据

- 独立验证日期为 2026-12-01（Asia/Shanghai）。实施报告登记的候选为 `82ac18503f4df0e7beedb76808ed97e727684538`，交付证据登记提交为 `7d94d6d51bedebc9794d00c9a949637373748cbd`。后者只有阶段 6 文档和验证材料。起始工作区仅有未跟踪的 `.idea/`。候选、原正式基线 `e5f717dd6725715609748ae30c9f5a715531c103` 和原可信 v2 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc` 分别核对。候选与原基线的后端、前端及阶段 1～5 历史验收目录在 Git 中一致。 [实施登记](../pre-freeze-resolution-implementation.md) · [输入与保护摘要](target/verified-inputs-and-scope.json) · [原可信 v2 独立报告](../gate-verification-03/review.md)
- 核对获批计划摘要 `22c3f6a121446e4a33f58b53647a7816bd779ec1061af95a0e7f1e804010481d` 及负责人批准时间 `2026-12-01T09:24:04.8769683+08:00`。批准范围包括规则、两层冻结、真实基线产品的证据采集和回归。本次批准未授权冻结正式业务契约、启用真实外部服务、使用专项预算或开工。独立实测从候选 Git blob 导出 18 个受保护文件，按字节执行。 [适配方案](../pre-freeze-resolution.md) · [批准记录](../pre-freeze-resolution-approval.json) · [Git 导出摘要](target/exported-source-sha256.json)

## 规则、冻结与覆盖

V3.1 两份指南与 `AGENTS.md` 在主要规则上一致。第一层冻结业务契约并取得负责人开工授权，之后才能改动业务代码和正式测试。6A、6B、6C 仅补充已批准的执行字段，逐批由 Reviewer 核对。第二层冻结在正式候选形成和登记之前完成。历史阶段沿用原批准与冻结规则，V3.0 原字节保留。开发指南 §11.0 的旧版引用和早期工具状态仍会让读者误读为当前指令，建议在修复交付时一并更正。原草案与新版逐项对照未发现业务验收要求被删除或放宽。 [逐字段变更](target/business-obligation-delta.json) · [输入校验](target/verified-inputs-and-scope.json)

| 检查 | 独立结果 |
| --- | --- |
| 第一层独立来源 | 外部传入的批准记录绑定 Git 全 SHA 和契约 blob SHA-256，并核对候选祖先及相同契约字节。缺外部批准、从候选目录自报批准、角色错误、摘要不匹配或缺少第一层引用，实际 CLI 均退出 1。 |
| 内容保护 | 比对整份检查、执行关联、场景变体和原断言。新版保留原 154 项、358 条原关联和 65 个变体。新增内容具体化原场景和断言。最低覆盖 151 项逐一删除均被拒绝。先期单元回归同时拒绝改预期、条件、预算、最低证据和原夹具固定值。 |
| 第二层、审查及时序 | 合法补充夹具 SHA 经审查链进入隔离正例。外部负责人批准晚于第一层冻结、审查摘要不匹配、候选先于冻结登记均拒绝。新版测试另覆盖缺少审查、错误前后摘要、审查早于第一层或晚于第二层批准。样例的审查凭据仅对应隔离验证，正式逐批 diff、断言、预检和独立签认需在本阶段实际准备。 |
| 版本、审批与隔离 | 证据契约降级为 v1 时实际 CLI 退出 1。原样例中的缺失和未知版本、正式入口误用、受保护工具变更均被拒绝。样例批准记录仅限测试。 |

[独立 CLI 对照](target/independent-control-results.json) · [专项测试](target/units.log) · [最低覆盖逐项删除](target/verified-inputs-and-scope.json)

## 真实 GASS 产品实测

从原正式基线的业务源码构建生产 JAR 和前端产物，使用隔离 SQLite、真实 Chrome、真实 JVM 和受控环回转发。匿名和错误会话读取均为 401，真实登录和身份核验为 200。两个文档导航使用不同 loader，第三次操作为同文档路由切换，在同一 loader 中产生新 HTTP/SSE 窗口。显式共享场景只引用第一个已核对窗口。DOM 选中的实际 runId 和版本、后端状态、转发及事件可逐项追溯。

断点触发了真实 Action 收据 SQL 写入错误。JVM PID 46020 回滚，重启后 JVM PID 62084 使用相同 SQLite 文件标识并重新认证。重试提交一个有效收据，幂等重试返回一致结果。正式入口拒绝该隔离样例。真实产品 CLI 正例验证 5 项检查、3 条实际命令和 23 个原始证据文件，实际退出 0。样例驱动自动写入的样例会话名称保留在原报告中，本轮命令、环境和产物均由独立执行重新取得。 [真实产品 CLI](target/product-live/cli-positive.json) · [独立观测摘要](target/independent-product-observations.json) · [原始浏览器采集](target/product-live/stage6-browser/capture.json) · [原始 JVM 采集](target/product-live/stage6-jvm-recovery/capture.json)

产品驱动的 8 个 CLI 拒绝用例均符合预期。新增对照也拒绝了跨 frame、DOM 版本错误以及实测事件序号低于或等于错误重连游标。以下两项例外均以同一真实采集为起点，重算报告、命令采集和证据索引的相应摘要，并通过真实 CLI 复验两次。两次均得到 `PASSED/0`，隔离标志始终保留。

| 缺陷 | 预期与实际 |
| --- | --- |
| **S6-PREFREEZE-001（MAJOR）** · REST 快照模拟时间失配 | 实际版本 0 的独立后端快照和原 REST 响应均为模拟时间 0。把浏览器 REST 响应记录改为同一版本的模拟时间 1，独立快照保持 0，CLI 两次都退出 0。该版本的快照来自后端的版本化重放。根因是 `verify_window` 只对账 `runId/version/entities/relations`，对 REST 时间只做不晚于窗口结束的上界检查。应拒绝同版本的时间冲突。 [对照差异](target/product-live/independent-rerun/rest-conflicting-version-time-delta.json) · [CLI](target/product-live/independent-rerun/rest-conflicting-version-time.json) |
| **S6-PREFREEZE-002（MAJOR）** · 同一 SSE 请求的持久事件逆序 | 同一真实 SSE 请求收到持久事件序号 3、4，CDP 顺序为 149、150。对照保留真实事件、游标、来源、版本和场景，仅交换两条 CDP 到达顺序。CLI 两次都退出 0。根因是 `verify_event` 只逐帧核对持久事件和游标，窗口未对同一请求核对送达顺序。应拒绝实际送达顺序与持久序号冲突。 [对照差异](target/product-live/independent-rerun/sse-reversed-persisted-order-delta.json) · [CLI](target/product-live/independent-rerun/sse-reversed-persisted-order.json) |

**已批准矩阵另有证据缺口。** 对照原 S6-34 的历史只读要求，现有产品浏览器窗口和受控转发账本只归档用于对账的 GET。驱动的真实 `POST /step` 确实让版本从 0→2→4→6，各窗口记录的方法仍都只有 GET。现有产品证据不足以验证历史窗口内零写请求，尤其无法区分零请求与被拒绝的写请求。原历史浏览器夹具的 GET/无计算断言通过，其范围为历史回归。正式的只读写入负例仍需落实到候选的产品采集契约。 [实测对照](target/independent-product-observations.json) · [历史浏览器复验](target/historical-browser.log)

## 原反例与全量回归

| 实际执行 | 独立结果 |
| --- | --- |
| 原七个反例及可信 v2 | 各原失败候选按原夹具复现。可信 v2 独立对照重放通过。本候选的旧隔离 CLI 正例退出 0，26 个拒绝对照及实际只导航一次的反例通过。HTTP 冒充 LLM、MCP 在本候选的独立环回夹具上继续拒绝，无 runtime 的状态占位和无关 JUnit 用例亦拒绝。 |
| 门禁测试 | `python -B -m unittest discover -v -s scripts/acceptance -p test_stage*.py` 退出 0，原 70 项与新增 11 项均通过。 |
| Maven、Spotless 及前端 | 候选 Maven 全量 175 项，Spotless 与架构检查退出 0。Vitest 在候选隔离源码与同锁定依赖上运行，14 个文件、86 项通过，生产构建退出 0。按锁文件从临时缓存离线安装时有缺失包，最终运行采用工作站已有安装的同锁定依赖并保留了失败日志。所有最终全量测试均无失败或跳过。 |
| 阶段 1～5 原记录和实际历史回归 | 原门禁和当前历史入口重跑 11 份正式报告，状态一致，正式通过数仍为 31、46、60、79、100。首轮阶段 1 原 BLOCKED 保留，阶段 2、3 首轮三份后移路径的证据按原摘要从 Git 恢复。恢复 23 个原样 Java 夹具，独立运行 19 套合计 59 个方法，覆盖全部 53 个冻结方法。首次重放缺隔离凭证、输出目录和参数化方法选择，日志保留。 |
| 历史浏览器、并发、HTTP 与重开 | 原浏览器夹具在两侧各 9 项通过。两侧并发均观测到 200/409、一次提交。候选进程重开基线 SQLite，三个已存运行对账差异为 0。实际采集两侧 HTTP 并核对查询参数与历史动作审计，差异为 0。 |

[原版重放](target/old-exact.log) · [可信 v2 重放](target/trusted-v2.log) · [本候选门禁](target/units.log) · [本候选协议对照](target/protocol-observer-controls.json) · [本候选无 runtime 状态对照](target/formal-state-controls.json) · [Maven](target/candidate-maven-meta.json) · [Vitest](target/vitest-final.xml) · [历史原门禁](target/historical-replays.json) · [历史 Java](target/historical-java-exact-result.json) · [历史产品回归](target/historical-runtime.log)

## 准入意见

- **专项适配 FAILED。** 保持原可信 v2 和原登记基线。修复对账缺陷、完成已批准的只读负例，再以新提交独立复验。当前候选不得登记为新可信版本。
- **第六阶段正式开工仍待准备和批准。** 完成适配复验后，由项目负责人确认可信 Git SHA、全套保护摘要并重新登记实际基线及 V3.1 指南摘要。对 S6-C01、S6-C02 的适用性、任何真实服务配置及专项预算分别作决定。完成可提前落实的历史、架构和门禁绑定及阶段分配，经 Reviewer 核对第一层原始业务契约并由负责人批准冻结，另取得明确开工授权后才能进入 6A。
- **正式候选和验收。** 6A、6B、6C 的执行绑定按批准阶段逐批独立审查，负责人再批准第二层完整草案和摘要。第二层冻结后才形成并登记正式候选，并按冻结清单实跑。

本轮交付仅包含独立报告与证据，候选源代码、原适配标准、历史冻结和门禁记录未发生变更。隔离样例中的冻结和 `attempt-01` 证据位于本轮目录。 [证据索引](evidence-index.json)
