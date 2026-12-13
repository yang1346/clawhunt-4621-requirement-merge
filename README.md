# 交付物 — #4621 PCB 工程资料 AI 识别（4/5）：分散在七八处的同一要求归并 + 冲突检查，输出带出处的订单要求清单（预算 ¥1,000）

本目录是买家可见的交付树，包含：

- `solution/` — 实现代码（与项目源目录一致）
- `fixtures/` — 虚构样例数据与预期答案文件
- `PLAN.md` — 执行计划、验收标准清单、测试计划与诚实边界
- `SHA256SUMS` — 逐文件 SHA-256（聚合哈希见 `MANIFEST.md` 的 `aggregate_sha256`）

## 复核方式（可直接运行，不需要网络）

```bash
python verify_delivery.py
```

该脚本用标准库重算 `SHA256SUMS` 中每个文件的哈希并逐条比对；它以退出码 0 表示「交付树与哈希清单完全一致」。

测试不在本交付树内（避免在副本里误测）：测试位于项目源目录 `tests/`，真实执行记录与逐条证据见项目 `evidence/RUNLOG.json` 与 `evidence/CRITERIA_EVIDENCE.md`，`PLAN.md` 第 5 节给出「验收标准 → 测试节点」的对应。

证据均为文本：运行记录、测试输出、文件哈希。

## 测试与证据

- 测试源码随交付提供在 `tests/`（同一份也留在项目源目录 `Projects/4621/tests/`），已真实执行；每条验收标准对应的测试节点见第 4 节与 `PLAN.md` 第 5 节。
- 真实执行记录：项目 `evidence/RUNLOG.json`；逐条证据表：`evidence/CRITERIA_EVIDENCE.md`；质量门禁：`evidence/QUALITY_REPORT.md`。
- 交付树自校验：`SHA256SUMS` 列出交付树内每个文件的 SHA-256（`evidence/MANIFEST.md` 同源）。

---

## 完整交付文档

本文件的篇幅只覆盖概要；**交付主文档、逐条验收对应表、实测数字与已知边界**都在 `README.project.md`，请以它为准。
