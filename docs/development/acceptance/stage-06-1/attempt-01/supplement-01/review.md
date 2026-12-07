# GASS Stage 6.1 第一次正式独立验收补充报告

**TECHNICAL_REVIEW_PASSED_PENDING_OWNER_UI_CONFIRMATION**

补充执行关闭了首轮 7 项专项技术阻塞。候选的 26 项技术必验已全部通过。负责人四态实际视觉及交互确认（S61-G03）仍待完成，正式独立验收和准入决定待负责人确认后形成。本轮未确认实际产品缺陷。

## 候选与验证范围

| 核验项 | 实际值 |
| --- | --- |
| 正式候选 | e8cc2eda2b0dcd930bee1f616e47a8a34075951f |
| 正式开发基线 | be4600154e0345b4a0545a147429518c673cb845 |
| 冻结清单 SHA-256 | 986d61673928e8072f85e8501c7bb35d0330999226a7a39f41fa718bc34c7c97 |
| 首轮证据 | 1,324 份摘要全部匹配，首轮报告、结果、累计映射、索引及缺陷清单原样保留 |
| 补充证据 | 436 份，包含实际命令、原始 HTTP/SSE、Chromium 截图和 SQLite 观测 |

按负责人授权复用同一候选首轮已通过且摘要核对一致的证据，补跑剩余场景。独立临时驱动只控制真实响应的交付时间。候选业务、冻结契约、原断言和原门禁脚本均保持原样。 [首轮完整性](target/first-round-integrity.json) · [候选和冻结复核](target/final-integrity.json) · [实际命令与运行绑定](target/runtime-bindings.json)

## 原阻塞关闭情况

| 检查 | 补充结论 | 实际观察 |
| --- | --- | --- |
| S61-A03 | PASSED | 真实 Chromium 原生按键触发面板折叠与恢复，打开对象选择、实际改变所选对象，历史定位及播放推进到下一序号。真实 404 与恢复均已核对；首轮保留的中英文、1024×768、图例和五区测量覆盖其余布局条款。 [证据](target/browser-keyboard-verified.json) |
| S61-A04 | PASSED | 旧、新两入口及同一运行零额外写入沿用已复核首轮证据。冻结旧浏览器场景在另一运行撤权后保留真实 HTTP 200 响应，进入真实 T1/v2 目标运行并建立 SSE 后再释放。前一运行的 D、晚到状态和授权没有污染当前图谱，当前前后持久化状态相等。 [证据](target/historical-switch-review.json) |
| S61-A05 | PASSED | 用无模型、具有待办的隔离运行通过键盘实际执行单步，并以该 HTTP 请求的同一幂等键复发，事件、状态和效果未增加。另一独立挂起本地模型场景在同一 Chromium 内完成继续、暂停和停止。实际返回 RUNNING、PAUSED、STOPPED；用原生 SSE 再次取回终止 #20，与 REST 和 SQLite 一致。 [证据](target/browser-controls-verified/control-step.json) |
| S61-B03 | PASSED | 真实快照中，两条启用平行边使缺少精确关系身份的旧式路径标为 AMBIGUOUS；禁用第二条后，同一计算位置通过实际 Chromium 与 REST 仅定位 access_a。两个同名对象保留不同 ID，保持正确路径及人员数，历史证据的坐标和原关系完整保留。 [证据](target/unique-parallel-browser.json) |
| S61-B05 | PASSED | 实际运行历史 T0/v1 的状态变化和 T1/v3 的研判查询分开定位。同一浏览器切换证据、高亮和子图，清除并恢复实时；展示窗口前后原事件逐项相等。另显式继续运行，真实 SSE 推进到新版本，已固定的历史证据仍停留在其原序号与 v1。对象检查器、证据选择、差异定位及关系身份同时以同一候选的基础浏览器结果对账。 [证据](target/browser-versions/version-old-evidence.json) |
| S61-B06 | PASSED | 真实受权图谱证据 HTTP 200 包含 D、关联及原属性。用同一浏览器暂缓交付该真实响应，提交撤权并见到实际 SSE 和服务端落库，之后新读返回 404。释放原响应后没有复现无效高亮或详情，同角色只保留 C，另一合法分支前后状态一致。采用首轮针对跨运行、父未来、伪造及版本不符的已复核断言。 [证据](target/browser-revocation-isolated.json) |
| S61-R03 | PASSED | 首轮既有工程与历史通过证据完成摘要核对。S6-11 和 S6-34 两个原冻结空图窗口通过；S6-34 旧界面跨运行撤权原断言退出 0，并补齐独立 REST/SSE/SQLite 对账。补齐全部剩余关联和变体。 [证据](target/original-empty-workspace-retry.json) |
| S61-G03 | 待负责人确认 | 已提供同一实际候选四态的 1440×900 与 1920×1080 截图、对应运行、地址及授权人工干预步骤。负责人实际视觉和交互的签认仍待取得。 [证据](target/owner-views-verified/identity.json) |

运行控制使用两个真实隔离运行。纯 ECA 用例实际单步并以原 HTTP 幂等键重试，事件、状态和效果未增加。待办用例实际继续、暂停和停止。第一次控制驱动在按钮与 REST 已到终态时结束，尚未收到 SSE 终止帧，保留实际退出 1。随后在同一候选、同一 JVM 和运行上从序号 19 订阅真实 SSE，取得终止序号 20，并与 REST、SQLite 对账。 [控制轨迹](target/browser-controls-verified/network-sse.json) · [终态 SSE](target/control-poststate/control-sse-replay.json) · [持久状态](target/runtime-revocation-controls/controls-done.json)

跨版本展示前后原事件逐项相等。另显式继续推演来制造实时更新，期间服务端由 v3 推进至 v4，Chromium 仍维持原证据 T0/v1、#6。此准备分支后续收到本地模型执行错误。正常设备业务闭环已独立执行并归档。 [展示前后](target/browser-versions/version-full-and-return.json) · [真实实时更新](target/browser-versions/version-observe-while-live-event.json) · [设备业务闭环](target/comparison-actual/device-http-sqlite.json)

撤权窗口保留含 D、关系和属性的真实 HTTP 200 响应。撤权成功且连接收到 SSE 后，同一证据新读返回 404。旧响应交付后失效高亮及详情没有恢复，另一合法分支状态保持一致。 [授权前](target/browser-revocation-isolated/revoke-visible-before.json) · [撤权后](target/browser-revocation-isolated/revoke-after-old-delivery.json) · [SQLite 观测](target/runtime-revocation-controls/security-done.json)

最终界面优化十二项已通过。补测真实 90 字业务名称、391 字符参数及 1024×768 视口，表单内容保持在容器内，实际提交后参数原样持久化，只有一份 ACTION_ACCEPTED 收据。 [实际布局](target/long-action-valid-browser/long-action-layout.json) · [原始收据](target/long-action-valid-browser/long-action-receipt.json)

## 历史累计覆盖

| 冻结范围 | 已通过 | 原批准不适用 | 未覆盖 |
| --- | ---: | ---: | ---: |
| 154 项历史检查 | 151 | 3 | 0 |
| 358 条验证关联 | 355 | 3 | 0 |
| 65 个场景变体 | 65 | 0 | 0 |

原 S6-11 和 S6-34 空图断言使用候选产物及原批准独立夹具执行。两个 Chromium 文档的真实 HTTP、SSE 及 SQLite 均对齐 T0/v0，唯一持久事件为 RUN_STARTED，实际验证中英文、键盘、错误和恢复。 [原空图执行](target/original-empty/result.json)

S6-34 跨运行撤权窗口保留原设备夹具及业务断言。旧浏览器命令退出 0，在 T1/v2 的目标运行建立 SSE 后才交付先前运行的真实响应。旧取证工具遇带运行标识的深链格式后退出 1，原记录保留。独立复核重新核对同一文档周期、实际身份、HTTP/SSE 和 SQLite，退出 0。 [原执行记录](target/historical-switch/runtime.json) · [独立对账](target/historical-switch-review.json)

继续使用同一候选首轮工程和累计实跑证据，包括后端 220 项、前端 116 项、原样历史 110 项、类型化证明 36 项，以及 Spotless、架构与生产构建。原批准的三个真实外部服务不适用条件保持有效。Stage 6 原自动门禁历史状态仍为 BLOCKED、退出码 2、nextStageAllowed=false。 [累计执行和引用](cumulative-regression-coverage.json) · [窗口覆盖](historical-browser-coverage.json) · [原 Stage 6 门禁报告](../target/historical-original/approved-stage6-gate-report.json)

## 负责人确认与正式准入

已提供四态 1440×900 和 1920×1080 的真实首屏、运行地址，以及授权干预入口和步骤。待批知识窗口依照产品的五分钟有效期，超时后可复用归档画面，现场操作需使用新待批运行。负责人签认仍待补充，当前阶段准入待定。 [四态确认材料](owner-visual-confirmation/README.md)

[全部 27 项结果](result.json) · [原阻塞关闭记录](blocker-closure.json) · [补充证据索引](evidence-index.json) · [缺陷清单](defects.json)
