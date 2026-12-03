# S6-11 / S6-34 空图浏览器独立复核

## 执行身份

本次执行仅覆盖第一层冻结契约中两个 empty-legacy 窗口。`s6-11-observed` 对应 S6-11，`s6-34-i18n-keyboard-and-errors` 对应 S6-34。原冻结输入、T0/v0 预期和两项正负向断言保留。使用业务源码提交 `a09f5284e6a1021864ac866e9accf38329d1557f` 的生产构建，JAR SHA-256 为 `ccb51ff6d8b31a5f58397122b06f48281ee00360e7a804694d2ecd7939de9f98`，前端入口 SHA-256 为 `53022183045486aed3203fa3f8ec6213f1f4fe2a2fcdc6bd02d358d51ee7661c`。执行环境为 Windows、JDK 21.0.8、Python 3.12.7、Node 24.22.1、Chrome 158.0.8127.107 和新建隔离 SQLite。业务输入只包含本地合成空图，无 Agent、模型和外部 provider。

## 逐项结论

| 检查和冻结断言 | 实测结论 | 业务行为 |
| --- | --- | --- |
| S6-11 / `STAGE6-BROWSER/s6-11-observed` | 独立实测通过 | 真实工作台从中文到英文再恢复中文，Chrome 无障碍树识别语言控件、运行选择框和图谱区域。实际 Tab、Shift+Tab、Enter 使焦点按顺序进入操作控件。空图、未知类型回退、真实 HTTP 错误和恢复各有独立 DOM、AX 和截图；同一运行在前后 HTTP 和 SQLite 一直为 T0/v0。 |
| S6-34 / `STAGE6-BROWSER/s6-34-i18n-keyboard-and-errors` | 独立实测通过 | 使用另一空运行和新浏览器文档重做相同输入。实际键盘控制能到达本地化按钮和工作台 Refresh。原生 SSE 从游标零取得真实初始化事件，跨运行未知负例送入带合成私有标记的数据后，当前 DOM、AX 及页面内容均没有该标记。 |

两次运行均由真实 GASS 的 `POST /api/worlds`、`POST /api/scenarios`、`POST /api/scenarios/{id}/runs` 创建。创建后独立校验 `READ_ONLY`、空实体和空关系、无待处理队列，图谱显示中英文空图提示，计算单步、继续、暂停和停止控制均禁用。浏览器读操作前后的真实 HTTP、版本零快照、持久化日志、预算、调度队列、研判、Action 收据和知识导入记录保持相同。事件数组各只有一个 `RUN_STARTED#1`，时钟 0，已由 Chrome DevTools Network 域见证的原生 EventSource、真实服务原始 SSE 帧、HTTP 和 SQLite 相互核验。浏览器交互全程 API 请求的方法均为 GET。Run/State/Replay/Events/Agents/Tasks/Requests/Scheduling 均实际返回 HTTP 200。

HTTP 负例通过 Chrome DevTools 把工作台键盘 Refresh 发起的单个状态 GET 路由到实际局部服务的不存在运行。由 GASS 生成原始 HTTP 404 `{"message":"Resource not found"}`，真实工作台显示对应 alert、保持 Refresh 焦点，再用同一控件恢复原运行。未知类型和跨运行数据是与真实网络证据区分的浏览器侧兼容负例，送入实际 EventSource 对象的应用处理路径。未知类型正常以公开回退文本呈现，跨运行帧被拒绝。合成帧没有进入原生网络帧或 SQLite。两项真实后态和事件数组与前态逐字段相等。

## 场景列表正常入口

另以同一最终构建执行 `--via-workspace`。S6-11 先从正常场景列表点击已保存空场景的“创建暂停运行”。实际只有一条业务写请求，`POST /api/scenarios/{id}/runs` 返回 HTTP 200 和 `READ_ONLY`。工作台实际导航到返回的运行，`GET /state` 返回 200，DOM 显示状态版本 0，没有错误或 `initial-input` 请求。随后以这个实际创建的运行继续 S6-11 的全部冻结观察，第二窗使用另一空运行，两个窗口均再次通过。入口网络和前后截图单独归档。

## 复现命令

```powershell
$repo = 'D:/myprog/idea_21/gass'
$review = "$repo/backend/target/s6-empty-final"
& D:/tools/miniconda3/python.exe -B "$review/empty-run-review.py" --repo $repo `
  --java <JAVA_HOME>/bin/java.exe `
  --jar "$repo/backend/bootstart/target/bootstart-0.0.1-SNAPSHOT.jar" `
  --dist "$repo/backend/target/stage6-empty-final-dist" `
  --browser 'C:/Program Files/Google/Chrome/Application/chrome.exe' `
  --output "$review/exact-a09f528-workspace-replay" `
  --git a09f5284e6a1021864ac866e9accf38329d1557f --via-workspace
```

正式准备实测结果见 [正常场景入口执行结果](exact-a09f528-workspace/result.json) 和 [直接 API 建运行的对照结果](exact-a09f528/result.json)。可归档的合成原始证据见 [evidence-index.json](evidence-index.json) 及逐窗目录。索引不包含 SQLite 文件、浏览器 profile 或登录会话。该结论属于两项独立业务验证，正式候选及第二层冻结后仍须按负责人批准的正式流程在实际候选上重新执行。本次未修改冻结契约、受保护门禁或产品代码。
