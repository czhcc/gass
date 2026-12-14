# 首批场景专项基线补测

本记录对应 02ef7a901acd876e41ec67010b878b8bdd80aa02 的产品与测试。准备提交 59a0884 只新增专项文档。以下是既有能力复核，不能计为 DF、GEN 或新候选通过。

## 历史回归

沿用阶段七正式执行计划中的环境变量。使用 JDK 21、显式 Mockito 5.23.0 javaagent、Chromium 158 与 pnpm 生产构建。首次历史执行未加载 javaagent，退出 1。重跑过程中使用的命令如下。

| 命令 | 退出码 | 实测 |
| --- | --- | --- |
| python -B review-fixtures/stage-06/run-historical-proof.py --output /tmp/hist2 | 1 | 原样 110 项、补充观测 4 项通过。随后 Chromium 等待 pending external candidate 超时，整体未通过 |
| python -B review-fixtures/stage-06/workbench-browser.py --java /tmp/jdk/bin/java --jar /tmp/hist2/backend/bootstart/target/bootstart-0.0.1-SNAPSHOT.jar --output /tmp/br2 --closeout --browser /tmp/chromium --dist "$PWD/frontend/dist" | 0 | 使用同一 Jar、原脚本及全新数据库，未改选择器或断言 |
| python -B /tmp/resume.py | 0 | 临时续跑脚本读取本轮原始观测、成功重跑的浏览器结果与 request-forks.json，在原 measure 中继续执行拒绝反例，再调用原 run_typed。36/36 匹配 |

保留首次超时，原因未完全确定。分段成功不代表单命令执行成功。

## 既有授权与历史评价

- 在隔离环境将 JDK 的 bin/java.exe 链接至 bin/java。首次 Windows 路径缺失退出 1，随后 GASS_7D_AUTH_RUN=baseline02 python -B docs/development/acceptance/stage-07/7d/fixtures/report-authorization.py 退出 0。历史报告 T1/v3/#54 读权限收窄，撤权 #55 与 SSE、数据库一致，兄弟分支保留原权限，本地模型与提供方累计调用数前后均为 8 和 4。
- bash /tmp/late 5 退出 0。基于历史夹具另建隔离样本，评价配置为 T1、AUTHORIZED_TYPES、DEVICE、SNAPSHOT、COUNT、status=STANDBY。调试中无条件时序计数不合法、脚本缩进、时点未达及 FINAL 与快照口径差异分别导致前四次退出 1。未改原产品及历史断言。
- Chromium 通过真实授权会话进入历史坐标，暂存服务器已返回的评价响应。撤权后等待同页刷新再释放旧响应，观测 T1/v3/#54，适用数与待机数从 3/1 变成 2/0，兄弟支 3/1。截图在同一页面依次使用 1440×900、1920×1080。此处验证客户端失效和服务端重新投影，浏览器可取消旧请求，不能证明已取消请求的响应体仍被客户端消费。
- 基线通用关联图仍展示历史场景五个对象，评价只列授权对象。后续按 GEN-15 核实画布授权上下文、服务端投影及失效清理，不能用本次评价结果代替。
