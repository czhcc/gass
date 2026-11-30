# 第六阶段 Stage Gate 基础设施收尾归档

第三轮独立验证通过候选 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc`。`S6-GATE-INFRA-001`、`002`、`003` 均已关闭。 [收尾总结](../../../acceptance/stage-06/gate-adaptation-summary.md)

## 证据来源

- 首轮至第三轮分别核对 274、499、789 份在原索引登记的证据。独立报告、缺陷记录和证据索引保留在原目录。 [首轮](../../../acceptance/stage-06/gate-adaptation-verification.md) · [第二轮](../../../acceptance/stage-06/gate-verification-02/review.md) · [第三轮](../../../acceptance/stage-06/gate-verification-03/review.md)
- 从 GitHub `review/stage-06-gate` 取回 `7e886460b95563bab8a82645657339c8d80b12b8`，确认其直接父提交为第二次失败候选。恢复原评审目录及其 71 份已编目夹具与证据。第三轮当时使用前两轮独立原始索引核验了 773 份摘要，仍按原报告保留该复现记录。远程评审分支的第二轮索引此前仅对 `sourcePath` 做过路径脱敏，本次保留本地独立原始索引的精确字节和已发布副本。 [原专项评审](../README.md) · [原归档索引](../archive-index.json) · [已发布的第二轮索引](round-02/published-evidence-index.json)
- 本目录另保存第三轮 91 份关键夹具及证据。独立 CLI 正例的 40 个索引资产全部归档，另有独立浏览器、共享、单次导航反例、双 JVM 同库恢复、无 runtime 状态和协议对照。索引登记每项原路径、原 SHA-256、归档路径、归档 SHA-256 和路径替换记录。原始目录保留。脱敏副本中的路径与原始运行摘要用于追溯，重新执行时会生成新的隔离身份和摘要。 [归档索引](archive-index.json) · [独立 CLI 正例](round-03/evidence/reviewer-cli-final/cli-independent-positive.json) · [单次导航反例](round-03/evidence/single-navigation/cli-single-navigation.json)

## 重放

在仓库根目录执行。选取新的独立输出目录，填写本机 JDK 21、Node、Chrome 和 SQLite JDBC 的实际路径。前两轮原样对照使用固定旧候选，第三轮重放按通过候选逐文件导出并核对 13 个受保护 Git blob。

```powershell
python -B docs/development/review/stage-06-gate/reproduce.py --case all `
  --output "<旧版复现目录>" --java "<java>" --node "<node>" `
  --chrome "<Chrome>" --sqlite-jar "<SQLite JDBC>"

python -B docs/development/review/stage-06-gate/closeout/reproduce-v2.py --case all `
  --output "<新版独立复现目录>" --java "<java>" --node "<node>" `
  --chrome "<Chrome>" --sqlite-jar "<SQLite JDBC>"
```

新版隔离 CLI 正例应退出 0，且 `executionMode=infrastructure`、`nextStageAllowed=false`。真实单次导航拒绝对照可在另一个新目录用候选的 `scripts/acceptance/stage6_infra_smoke.py --single-navigation` 执行，相同工具参数必填。驱动应完成，内部 CLI 应退出 2。协议夹具以独立环回服务验证协议内容和冻结匹配，正式真实服务使用另行批准的配置。
