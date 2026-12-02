# 第六阶段同基线设备分支独立复核

审查会话 `/root/closeout_reviewer`。证据基于两次原 Chromium 观察和两对额外隔离的同一父级对照。实际审查对象是 `s6-36-same-baseline-fork`、`e2e-n-device-drive-and-fork`。

## 原始观察和执行

命令均在仓库根目录执行，输出在本目录。原浏览器证据由 `backend/target/s6dwdev12` 的真实隔离 Chromium/V3.1 观察生成，驱动实际退出0。以下命令使用本机已有 Python 和 JDK 21。

```powershell
python -B backend/target/revised-device-review/verify-original-two.py
python -B backend/target/revised-device-review-live.py
python -B backend/target/revised-device-review/verify-revised-mapping.py
```

- 原两个窗口对账于 `2026-12-02T17:29:52.095376+08:00` 退出0。记录 `original-two-review.json` SHA-256 `27ec484d7b2d81735253ace9fbd1e74a10290b2f13730bcadb26cc7ede675c43`。
- `s6-36-same-baseline-fork-raw.json` SHA-256 `4f4f3080fcd7f7e3f6dbe8257506f362368df5e6f5c7a6ec74fe0ad89defc991`。
- `e2e-n-device-drive-and-fork-raw.json` SHA-256 `c6b8447c6df167b0bed8e14111696df98968ba5d594c72fe221db492816d26db`。
- 同一父级对照和活租约隔离复跑于 `2026-12-02T17:30:56.431399+08:00` 退出0。记录 `live-paired-runs-r2/live-pairs.json` SHA-256 `dbb642f6090ef247b0d4fc6e26b381dd3f4b1cd6ca42f5e169e90640927775e1`。真实环回 JVM 和确定性本地协议，使用原冻结 `device-closed-loop.py` Git 字节 SHA-256 `da22bbfa4e2d90decf5c0776df6c4c2c26543b50f0eceafd86b7b01917c97224`，生产目录在所用构建来源与审查基线之间无差异。

## 两个原窗口逐事件裁决

| 边界 | 原始观察核对 |
| --- | --- |
| 父子与只读观察 | 两组各有独立父和子，父切点均 #54、T1/v3。子窗各80条完整事件逐字一致于只读 SQLite；每窗 before #7 和 after #80 的原摘要一致。父快照与子初值同实体/关系，父保留原状态与完整54条事件。Chrome、真实 HTTP/SSE、DOM 与原冻结状态投影一致。 |
| #3～#7 原记忆 | #3/#4 恰分别归源父 Worker，#5 的任务、角色、v2、A/B/C 授权和完整内容恰等于同一父 #51 的 Master review，#6/#7 恰复制父两次已提交 Action 的记忆。#1～#7 无新 Action、模型调用、世界变更或导入。 |
| #8、#10、#15 及请求完成 | 实际继承 parent #18 业务因果、原 request ID、规则及其修订、源键和轮次1。子实际 v3/coverage0 领取一次，使用新 Master 和新 s6-action 任务；查询只显示 C/D。独立补采拿到真实 SQLite 活 lease8、当时零收据，完成 #34 后 lease NULL。父和另一子不受影响。 |
| T1/v3 到 T3/v6 | #19 激活备份 D 一次，命令与 Worker task 和任务收据 #21 一致。#39 T2 的 SETTLE_C 来自父 #18 继承调度；#45 T2 的 RESTORE_C 指向子 #20 提交的真实触发事件。子仅三条独立合法收据，#34 请求完成后才推进 T2。无重复导入、外部写回或 E 状态变化。 |
| 合法额外 T3 | #61～#76 是新轮2的 Master、有限查询子任务和局部证明。#68 仅查 C、有效参数 entityId=C/limit50/offset0、v6/coverage0、授权 A/B/C；实际返回 C RUNNING。#72 同一冻结契约 RUN_GRAPH 引用#68，#77 ANSWERED 及 NO_CONDITIONS，#78 HORIZON_REACHED 无 pending，#80 可用复核仅引用#72。 |
| 同切点干预对照 | 两个独立父分别在同一个真实#54/T1/v3创建 protected 和 no-intervention 两子。各对知识基线相同，只 C/D 最终有差异。控制只有 SETTLE_C；保护另外有合法 ACTIVATE 和 RESTORE。父保留原来源，保护支 D 同时保有 EXTERNAL 和 SIMULATED 来源，控制支保有 EXTERNAL。真实比较和来源 GET 前后完全相等。 |

原冻结两窗各29个必需事件都恰有一次，原禁止项均未出现，原因果引用全部对齐。识别出额外且非原通用辅助的14条实际记录，明确为序号 5、8、10、15、34、35、61、63、66、68、70、72、74、76。两条 T1 完成回调 #24/#26 在 Action 已提交且对应域事件入列后，在请求完成 #34、推进 T2 之前。真实领域排程及投递为 #32/#33。原事件匹配按较严格线性顺序首先在每窗 #5 拒绝，失败完整保留。

从原始证据及隔离复跑看，两条只在上述坐标和身份限定下可做独立裁决，未发现业务效果重复、状态或权限越界、错误评价。原浏览器窗口的活租约仅能由独立重放另行证明。同一闭环内存在可核查的后端对照，未把额外父级/子级冒充两个原浏览器窗口。第六阶段正式候选仍须按获批办法在其快照上重跑。

## 其他独立核对

- 迟到 Action 的原 JUnit、实际构建 stdout、归档和原夹具 pin 均对账。真实旧 lease13，正常 RESET proposal 随业务取消返回 `CancellationException`，同一 request 由 RUNNING 至 CANCELLED，T1/v1 与唯一旧 FAIL 收据精确不变。Java 216 项皆通过。详见 `late-action-independent.json`，SHA-256 `d2fb6fdaf942b3535a802012bc81ca78ff29a7512ca600f05fdb167e4c06739f`，实际核对时间 `2026-12-02T17:33:56.950488+08:00`。
- 按 SHA 绑定的 `mapping-independent.json` 静态复算 154 原检查、151 适用、3 原批准不适用、358 原校验链接、65 场景变体、448 执行路径。保留 123 A、28 B 和混合 B 下完整 A 义务，当前工具 765aab 具独立可信登记。原 CLI 真实 BLOCKED、退出2、nextStageAllowed=false，因为正式清单尚不存在。修订草案审批、以后正式151项实测和独立负责人准入另行进行。
