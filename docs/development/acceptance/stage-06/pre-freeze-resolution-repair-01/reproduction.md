# 第一次专项独立验证原样复现

失败候选为 `82ac18503f4df0e7beedb76808ed97e727684538`。原可信门禁为 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc`。原始报告、索引及证据没有修改。已核对索引登记的 773 个资产，全部与原始 SHA-256 匹配。原证据索引 SHA-256 为 `24742df07c314f941cae80dd2367e3d6822da9039e70140d1f774a7c22661072`。 [独立报告](../pre-freeze-resolution-review/review.md) · [独立索引](../pre-freeze-resolution-review/evidence-index.json)

从失败候选逐字节导出 18 个保护文件和两份产品夹具，用实际 GASS 基线构建并运行旧版 `stage6_infra_smoke.py --real-product`。然后在独立目录运行原 `product_controls_repeat.py` 和 `product_fact_audit.py`。三份 Reviewer 脚本按原索引核对字节。测试重新使用现场实际运行，并保留 Reviewer 的变异及预期，未采用候选现行实现代替失败版本。

| 独立编号 | 原输入的改动 | 原预期 | 旧候选重放 |
| --- | --- | --- | --- |
| S6-PREFREEZE-001 | 同一观测点仅把浏览器 REST 的模拟时间改为另一个有效数字，原版本快照、运行身份及图谱不变。重算两份文件及索引摘要。 | CLI 退出 1，原因包含 REST 状态不一致 | 实际退出 0 |
| S6-PREFREEZE-002 | 保留真实 SSE 事件、游标和连接。仅交换同一连接两条帧的 CDP 到达 ordinal。重算相应摘要。 | CLI 退出 1，原因包含 SSE 事件顺序 | 实际退出 0 |
| S6-34 历史只读缺口 | 旧真实工作台用实际 POST 推进版本 0→2→4→6，Chrome 类型化记录和转发账本均只显示 GET。 | 证据须能区分没有写请求与实际写请求（含被拒绝请求） | 独立审计确认无法区分 |

默认以 Python 3.12、Node 24、JDK 21、Maven 3.9.16、pnpm 11.25.0 及本机 Chrome 执行。复制下列三个原样脚本到新独立目录，令旧版驱动在该目录生成 `product-live`。然后运行 `python -B product_controls_repeat.py` 和 `python -B product_fact_audit.py`。两条重大缺陷的原变异、旧 CLI 输出和摘要见 [本轮证据索引](evidence-index.json)。

- [原 CLI 反例脚本](artifacts/original/product_controls_repeat.py)
- [原事实审计脚本](artifacts/original/product_fact_audit.py)
- [原执行支持](artifacts/original/run_review.py)
