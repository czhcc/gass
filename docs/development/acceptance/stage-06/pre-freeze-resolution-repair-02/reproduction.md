# 原始反例复现

第二次独立验证对固定候选 `8f647d8bc9c91030c47b0c6b8add08f3d87a8dcc` 提交三组内容变异。原标准要求三组均被拒绝。证据清单字段结构与类型化证据 schema、冻结输入、运行候选、其余原始证据及报告预期保持原样。 [独立报告](../pre-freeze-resolution-review-02/review.md) · [独立证据索引](../pre-freeze-resolution-review-02/evidence-index.json)

| 原样变异 | 失败候选实际退出码 | 新候选语义等价变异实际退出码 |
| --- | ---: | ---: |
| 保留断开记录，游标 113 改为 112 | 1 | 1，实际请求游标与客户端确认位置不同 |
| 只删对应代理断开观测 | 0 | 1，缺少对应连接的断开证明 |
| 删对应代理断开观测，游标 113 改为 112 | 0 | 1，缺少对应连接的断开证明 |

在失败候选重新执行时，从 Reviewer 原目录读取并直接提交原始 `capture.json` 和 `evidence-index.json` 字节。原反例脚本、三个差异文件和本轮全部实际报告均有独立归档。原始大型证据仍在 Reviewer 的隔离目录，SHA-256 记录在重放结果和归档索引中。 [原始变异及退出](artifacts/original) · [重放报告](artifacts/replayed-original)

从仓库根目录，在 Reviewer 原隔离产物仍可用的环境执行：

```powershell
python -B docs/development/acceptance/stage-06/pre-freeze-resolution-repair-02/reproduce-original.py `
  docs/development/acceptance/stage-06/pre-freeze-resolution-review-02/target `
  backend/target/stage06-resolution-repair-02/replayed-original
```

重放脚本从原命令行记录解析 Reviewer 隔离目录，核对旧工具摘要，并临时提交原样输入。每份旧输入在执行后恢复并复核，目录在重放期间需独占使用。输出目录须为新路径。代码块示例以 `python` 代表已配置的本机 Python。

新候选使用原隔离测试入口 `stage6_infra_smoke.py --real-product` 生成一份真实浏览器和真实双 JVM 证据。入口会在该真实样例上重跑 T04、T05、T06，并要求完整 CLI 返回对应诊断。需复查 Chrome 终止、缺帧、错连接或实际倒序对照时，可执行：

```powershell
python -B docs/development/acceptance/stage-06/pre-freeze-resolution-repair-02/recheck-cli.py `
  backend/target/stage06-resolution-repair-02/product-live `
  backend/target/stage06-resolution-repair-02/supplemental-cli
```

实际命令及归档条目见 [回归记录](regression-results.json) 和 [证据索引](evidence-index.json)。
