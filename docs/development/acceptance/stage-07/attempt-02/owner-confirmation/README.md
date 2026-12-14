# Stage 7 第二次候选局部负责人确认

正式候选 `d6422a98651239c6b03b037f2f394266e0088803`。仅复核历史「业务目标与评价」面板在授权撤销时的自动刷新。上一候选的四景签认继续按原 SHA 与时间保留。 [原负责人签认](../../attempt-01/supplement-01/final-confirmation/owner-confirmation.json)

1. 用本地隔离账号 `s6-operator` 打开[历史评价页](http://127.0.0.1:30761/#/workbench?run=59ee2a6a-3411-4d80-8ad8-123e03b2059a&event=54)。选择业务视角，展开「业务目标与评价」。T1/v3 #54 应显示授权设备数3、授权待机设备数1。
2. 保持历史页打开，在同一浏览器另一页打开[同运行实时页](http://127.0.0.1:30761/#/workbench?run=59ee2a6a-3411-4d80-8ad8-123e03b2059a)。进入「审批」并展开「撤销动态授权」。输入角色 `s6-master`，对象 `kg_9c8c37a8dfe3db6584dcf0508118aaef86469b2399ef9b15ff2814b23b3cb136`。提交前确认页签是本地隔离测试运行。
3. 返回历史页，保持原坐标和页面。面板应自动显示2和0。打开[兄弟分支](http://127.0.0.1:30761/#/workbench?run=09cb05c2-da72-459c-9b2c-ae82416f21b3)查看它自己的评价值3和1。
4. 核对截图中的迟到响应场景及兄弟分支。完成后请就当前完整 SHA 和本项受影响交互提供负责人确认。

本地测试账号凭证位于独立运行目录的 access.local.txt。截图来自同一候选的独立实测，每组运行身份由索引记录。 [撤权前](before-revoke.png) · [撤权后](after-revoke.png) · [迟到响应交付后](after-original-late-response.png) · [兄弟分支](sibling-preserved.png) · [身份及摘要](index.json)
