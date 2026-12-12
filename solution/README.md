# pcb_requirement_merge

把同一件生产要求分散在 3 处以上资料里的情况，归并成一份**每个取值都能追到全部出处和原文**的订单要求清单，
并检出互相矛盾的地方——**绝不悄悄合并成一个值**。

## 安装

```bash
python -m pip install -r requirements.txt      # pydantic v2, openpyxl, jinja2（可选）, pytest
```

不需要联网，不调用任何外部 API。

## 一条命令跑完

```bash
python -m pcb_requirement_merge merge --in fixtures/orders/order_01.json --out out/
```

产出四个文件：

| 文件 | 说明 |
| --- | --- |
| `out/requirements.json` | 权威结果，按单子约定的 JSON 结构 |
| `out/requirements.xlsx` | 一表一订单，冲突单元格标红 |
| `out/requirements.csv` | UTF-8-SIG，Excel 直接打开不乱码 |
| `out/compare.html` | 自包含对照页（内联样式、零外部请求），每条要求旁边是原文摘录，冲突行高亮 |

## 归并规则（摘要，全文见 `docs/MERGE_RULES.md`）

1. **分桶**：按 `(item_key, 单位归一后的桶)` 把各处说法归到同一个要求项；单位一律归一到整数（例如 1.6mm / 62mil / 0.062in → 1600 µm），不使用浮点相等比较。
2. **冲突判定**：同一个桶里出现**两个以上不同的归一值**即为冲突，输出全部候选值与各自出处，`status=needs_review`。
3. **显式覆盖**：只有当来源里写明 `supersedes` / 「以本邮件为准」这类覆盖关系时才收敛到一个值，并把被覆盖的值记进 `overrides`。
4. **未提及**：必填要求项在所有来源里都没出现 → 进 `missing[]`，并给出建议确认动作。

## 要求项清单

见 `docs/REQUIREMENT_ITEMS.md`（由代码里的 `REQUIREMENT_ITEMS` 数据表**生成**，改表即改文档，两者不会漂移）。

## 测试

```bash
python -m pytest -q tests
```

测试覆盖 8 条验收标准：一条命令产出全部产物、出处可追溯（空出处直接抛 `InvalidRequirement`）、
20 个模拟订单与预埋缺陷、冲突全部检出且不被合并、未提及清单、对照页自包含零外链、
文档与数据表一致、评分脚本可移植到陌生语料。

## 不支持 / 边界

- 不含识别方案本身（第 1–4 张单）；输入假定各来源已按约定 JSON 抽好。
- 对照页只用原文摘录，不使用截图（单子允许二选一）。
- 不含真实客户资料；`fixtures/` 下全部为自拟虚构数据（Acme Circuits / Northwind PCB）。

## 输出 JSON 结构

```json
{
  "order_id": "order_01",
  "requirements": [
    {
      "item_key": "board_thickness",
      "name_zh": "板厚",
      "value": {"canonical": 1600, "unit": "um", "display": "1.6 mm"},
      "status": "confirmed",
      "sources": [
        {"file": "order_01/drawing.json", "location": "layer:OUTLINE / para 2", "quote": "板厚 1.6mm"},
        {"file": "order_01/mail.json",    "location": "mail 2 / para 3",         "quote": "thickness 62 mil as discussed"}
      ],
      "overrides": [],
      "candidates": []
    }
  ],
  "changes": [],
  "missing": [],
  "stats": {"total": 1, "confirmed": 1, "needs_review": 0, "review_ratio": 0.0}
}
```

冲突条目把全部候选值放进 `candidates`，`status` 固定为 `needs_review`：

```json
{
  "item_key": "surface_finish",
  "status": "needs_review",
  "candidates": [
    {"value": {"canonical": "ENIG", "unit": "n/a", "display": "ENIG"},
     "sources": [{"file": "order_01/drawing.json", "location": "para 5", "quote": "表面处理：沉金"}]},
    {"value": {"canonical": "HASL", "unit": "n/a", "display": "HASL"},
     "sources": [{"file": "order_01/mail.json", "location": "mail 3 / para 1", "quote": "please use HASL instead"}]}
  ]
}
```

## 输入 JSON 结构（单子约定的 bundle）

```json
{
  "order_id": "order_01",
  "sources": [
    {"file": "order_01/drawing.json", "kind": "cad",   "items": [{"item": "板厚", "raw": "1.6mm", "location": "para 2", "quote": "板厚 1.6mm"}]},
    {"file": "order_01/mail.json",    "kind": "email", "items": [{"item": "thickness", "raw": "62 mil", "location": "mail 2 / para 3", "quote": "thickness 62 mil"}]}
  ]
}
```

`kind` 取值 `altium | cad | pdf | image | email | handwriting`，只用来填充出处与覆盖优先级，不改变归并逻辑。

## 为什么这样设计

- **出处强制非空**：`Requirement` 的构造函数里校验 `sources` 非空，空出处直接抛 `InvalidRequirement`，
  所以「每个取值都能追到全部出处」不是靠自觉而是被模型约束住的。
- **单位归一到整数**：用整数微米 / 埃 / 万分比存，比较时没有浮点误差，
  1.6mm、62mil、0.062in 三种写法会落进同一个桶。
- **绝不猜值**：冲突只列候选项，不做平均、不取最大、不取最早——除非来源里明确写了覆盖关系。
