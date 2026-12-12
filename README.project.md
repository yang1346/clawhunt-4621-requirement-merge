# 交付物 — #4621 PCB 工程资料 AI 识别（4/5）：分散在七八处的同一要求归并 + 冲突检查

本单交付一个**归并 + 冲突检查工具** `pcb_requirement_merge`：输入同一个订单从图纸、PDF、
手写注释、邮件等处已经抽取好的条目，输出一份**带全部出处与原文**的「订单要求清单」，
把互相矛盾的地方标成「冲突」交人判断，把哪里都没提到的要求项列成「未提及」。

本文件是买家可见的 README（项目仓库 `README.md` 与交付树 `deliverable/README.md` 是同一份）。
代码在 `solution/` 下，虚构数据与标准结果在 `fixtures/` 下，说明文档在 `docs/` 下，
测试源码在 `tests/` 下（同一相对路径在项目仓库与交付树里都能运行）。

> ### 数据声明（请先读）
> **本交付中的全部客户名、订单号、文件名、图纸/邮件内容均为虚构数据**：客户只有
> `Acme Circuits` 与 `Northwind PCB` 两个自拟名字，订单号形如 `ORD-4621-01`，
> 来源文件名形如 `ord01_altium.frag.json`。全部计算在本机离线完成，无外部请求、无第三方 SDK。
> 本单的输入是「已经抽取好的条目」，**不做**从原始 Altium/CAD/PDF 文件读内容（那是第 1–3 张单）。
> 证据形态一律为原文摘录（文本），不使用截图，也不引用图片。

---

## 1. 这次交付建了什么

| 工单要求（验收标准） | 本交付中的位置 |
| --- | --- |
| 可运行的工具、源码、安装与运行说明（#1） | `solution/pcb_requirement_merge/`（10 个模块）+ 本文件第 4 节 |
| 约定 JSON 入，要求清单 JSON 出，另可导出 Excel/CSV，每个取值可追到全部出处（#2） | `loader.py`（输入校验）、`merge.py`（归并）、`export.py`（json+xlsx+csv 同一函数产出） |
| ≥20 个模拟订单、每单 3 处以上来源、≥10 个预埋冲突或遗漏、附标准结果（#3） | `tools/make_orders.py`（种子生成器）、`fixtures/orders/`（20 个）、`fixtures/gold/orders/`（20 份人工标准结果） |
| 冲突全部检出、不悄悄合并、确定项错 0 条、如实报告复核占比（#4） | `merge.py` 的冲突规则 + `score.py` 的四项打分，实测数字见第 5 节 |
| 「未提及」清单列出预埋去掉的要求项（#5） | `merge.py::_missing_items` → `requirements.json` 的 `missing[]` |
| 浏览器可打开的对照页，每条要求旁有原文摘录（#6） | `render.py` → `compare.html`（单文件、内联样式、零外部请求） |
| 要求项清单与归并规则说明（#7） | `docs/REQUIREMENT_ITEMS.md`、`docs/MERGE_RULES.md`（均由代码数据表生成） |
| 换一份数据抽查同样按第 4 条验收（#8） | `score.py` 只吃「预测 JSON + 标准结果」两个入参，不硬编码任何路径 |

命令行入口（与投标承诺一致）：

```text
python -m pcb_requirement_merge merge --in <bundle.json 或目录> --out <输出目录>
```

---

## 2. 输入 JSON 约定

一个订单 = 一个 JSON 文件。字段如下（`loader.py` 用 pydantic v2 严格校验，不合约定直接报`LoadError`）：

```json
{
  "order_id": "ORD-4621-01",
  "customer": "Acme Circuits",
  "sources": [
    {"file": "ord01_altium.frag.json", "kind": "altium"},
    {"file": "ord01_email.frag.json",  "kind": "email"}
  ],
  "entries": [
    {
      "item_key": "surface_finish",
      "raw_value": "ENIG",
      "source": {
        "file": "ord01_altium.frag.json",
        "location": "Board Options / Layer Stack Manager",
        "quote": "表面处理: ENIG",
        "source_type": "altium",
        "coordinates": "X=12.5mm,Y=30.0mm"
      }
    }
  ]
}
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `order_id` / `customer` | 是 | 订单号与虚构客户名 |
| `sources[].file` / `kind` | 是 | 本订单来自哪些文件；`kind` ∈ altium / cad / pdf / email / handwritten / other |
| `entries[].item_key` | 是 | 要求项，必须在本交付的 11 项要求项表内（否则报错，避免拼错漏掉要求） |
| `entries[].raw_value` | 是 | 该处的写法原文，可以带单位、中文、缩写（`1.6mm` / `62 mil` / `1 oz` / `沉金` …） |
| `entries[].source.file/location/quote` | **是** | 出处三要素：文件名 + 页码或图层（邮件写第几封第几段）+ 原文摘录。缺一不可 |
| `entries[].source.coordinates` | 否 | 位置坐标（有就给） |
| `entries[].supersedes` | 否 | 本条目**显式**声明覆盖哪些文件（见第 3 节覆盖规则） |
| `entries[].authority` | 否 | 配合邮件原文里的「以本邮件为准」字样才生效，单独写无效 |

---

## 3. 归并规则（完整版见 `docs/MERGE_RULES.md`）

### 3.1 分桶与冲突判定

1. 每条条目按 `(item_key, 单位桶)` 分桶。单位先归一成**整数微单位**（`units.py`）：
   板厚 1 mm = 1 000 000 微单位、铜厚 1 oz = 34 500（纳米级，1 µm = 1000）、
   阻抗 1 Ω = 1 000 000、层数 1 层 = 1 000 000，枚举型（表面处理/板材/颜色）归一成统一 token。
   **比较只比整数或 token，从不比较浮点数，也不比较原始字符串**。
2. **同一个桶里出现不同归一化取值 = 冲突**。该行输出 `status=needs_review`、
   `value=null`、`conflict=true`，并在 `candidates[]` 里列出**每一个**候选值及其各自的全部出处。
   工具不会替客户挑一个。
3. 写法不同但值相同（`1.6mm` / `1.60 mm` / `1.6` / `1.6毫米`，或 `1oz` / `34.5 µm`）
   **不是**冲突，归并成一行的 `confirmed`，并在 `sources[]` 里保留每一处出处。

### 3.2 显式覆盖（以本邮件为准）

只有**写明依据**的才算覆盖，两种写法：

* 条目带 `"supersedes": ["某文件.json"]`；
* 邮件的 `quote` 原文里出现 **「以本邮件为准」/「以本次邮件为准」/「以此邮件为准」**。

覆盖发生后，该行收敛成覆盖者的取值、标 `confirmed`，并把被压掉的说法完整保留在
`overrides[]`（含原出处与覆盖依据 `basis`）。**没有写明依据的一律按冲突处理**——
工具不会自行假设「邮件一定比图纸新」。

### 3.3 无法归一化的取值

单位或写法不在要求项表内（例如「板做薄一点」），该条目**不参与取值比较**、不会被悄悄并入，
而是列进该行的 `unresolved[]`，整行标 `needs_review`。

### 3.4 「未提及」

11 个要求项里有 9 个属于**必确认集合**（层数、板厚、铜厚、板材、表面处理、阻焊颜色、字符颜色、
阻抗、公差）。这 9 项里任何一项在全部资料中一次都没出现，就进入 `missing[]`，
带中文名与建议的人工确认动作。验收标准与特殊工艺是可选备注项，**不**做未提及判断。

---

## 4. 安装与运行

需要 Python 3.11+。运行只依赖 `pydantic>=2`（Excel 用标准库 `zipfile` 直接写 OOXML，
YAML 用内置的零依赖子集解析器，**不需要** openpyxl / PyYAML / jinja2）。全部离线。

本节命令在**交付树根目录**（本文件所在目录）执行；`$PY` 换成你的 Python 解释器路径即可。

1. 归并一个订单，一次产出全部交付件（JSON / Excel / CSV / 对照页 / 摘要）：

```bash
$PY -m pcb_requirement_merge merge --in fixtures/orders/ord01.json --out Temp/out01
```

产出：`requirements.json`、`requirements.xlsx`、`requirements.csv`（UTF-8 with BOM）、
`compare.html`（双击即可用浏览器打开）、`summary.md`。
判定成功：命令打印 `{"ok": true, ...}` 且退出码为 0。

2. 跑完整个 20 个订单的语料：

```bash
$PY -m pcb_requirement_merge merge --in fixtures/orders --out Temp/corpus
```

每个订单在 `Temp/corpus/orders/<订单号>/` 下产出同一套文件，另有汇总 `Temp/corpus/corpus.json`。
目录里没有 `entries` 的 JSON（如生成器的 `manifest.json`）会自动跳过。

3. 用标准结果给这批输出打分（四个数：漏掉的条数 / 标确定却错了的条数 / 复核占比 / 冲突检出）：

```bash
$PY -m pcb_requirement_merge score --pred Temp/corpus/orders/ORD-4621-01 --gold fixtures/gold/orders
```

4. 按种子重新生成 20 个模拟订单（输出与随交付的 `fixtures/orders/*.json` 逐字节一致）：

```bash
$PY tools/make_orders.py --out Temp/orders
```

5. 重新从代码数据表生成两份文档（内容与随交付的 `docs/` 一致）：

```bash
$PY -m pcb_requirement_merge docs --out Temp/docs
```

退出码：`0` 正常；`1` 输入不合约定或运行失败（stderr 打印中文原因，不带堆栈）；
`2` 命令行参数错误。

> 交付树根目录下也可以直接用 `$PY -m pcb_requirement_merge`（包在 `solution/` 里，
> 已随交付提供 `pytest.ini`；若你的环境找不到包，先设 `PYTHONPATH=solution`）。

---

## 5. 实测数字（全部来自本次真实运行，可复跑）

语料：20 个模拟订单、每单 **4–5 处**来源、共 **369** 条抽取条目，归并成 **172** 行要求清单。
标准结果：`fixtures/gold/orders/*.yaml` 共 20 份，**人工按输入条目写定**，不由被测代码生成。

| 指标 | 实测 | 工单要求 |
| --- | ---: | --- |
| 模拟订单数 | **20** | ≥ 20 |
| 每单来源数（最少） | **4** | ≥ 3 |
| 预埋冲突数 / 检出数 | **41 / 41** | 全部检出 |
| 预埋遗漏数 / 出现在 `missing[]` | **21 / 21** | 全部列出 |
| 显式覆盖（以本邮件为准） | **8 处** | — |
| 带预埋冲突或遗漏的订单 | **20 / 20** | ≥ 10 |
| 漏掉的条数 | **0** | 必须是 0 |
| 标「确定」却错了的条数 | **0** | 必须是 0 |
| 冲突被悄悄合并成一个值 | **0** | 必须是 0 |
| `confirmed` 行数 / `needs_review` 行数 | **131 / 41** | — |
| **需人工复核占比** | **23.84%**（41 ÷ 172） | 如实报告 |
| 20 张对照页的外部请求数 | **0** | 自包含 |

预埋冲突按单子点名的类型分布：多处不同写法（repeated）、手写划改（handwritten）、
邮件推翻图纸（email）、互相矛盾（contradiction）；遗漏（unspecified）即 `missing[]` 那 21 项。

复跑方式：第 4 节第 2、3 条命令，或直接跑测试（见下一节）。

---

## 6. 如何跑测试

测试源码随交付提供在 `tests/`（项目仓库与交付树同路径）。在交付树根目录执行：

```bash
$PY -m pytest -q tests
```

逐条验收标准对应的测试节点：

| # | 验收标准 | 测试节点 |
| ---: | --- | --- |
| 1 | 可运行工具 + 源码 + 运行说明 | `tests/test_criteria_01.py::test_criteria_01_tool_sources_and_instructions` |
| 2 | 约定 JSON 入，带全部出处的要求清单出 | `tests/test_criteria_02.py::test_criteria_02_json_in_traceable_list_out` |
| 3 | ≥20 单 / 3 处以上来源 / ≥10 预埋缺陷 + 标准结果 | `tests/test_criteria_03.py::test_criteria_03_parametrized` |
| 4 | 冲突全检出、不悄悄合并、确定项错 0、如实报占比 | `tests/test_criteria_04.py::test_criteria_04_scored_on_the_test_set` |
| 5 | 未提及清单列出被去掉的要求项 | `tests/test_criteria_05.py::test_criteria_05_missing_list_matches_removed_items` |
| 6 | 浏览器可打开的对照页 + 原文摘录 | `tests/test_criteria_06.py::test_criteria_06_browser_page_with_excerpts` |
| 7 | 要求项清单 + 归并规则说明 | `tests/test_criteria_07.py::test_criteria_07_item_table_and_rules_shipped` |
| 8 | 换一份数据抽查同样按第 4 条验收 | `tests/test_criteria_08.py::test_criteria_08_foreign_corpus_reuse` |

投标承诺的 8 个测试文件及其用例：

| 测试文件 | 用例 |
| --- | --- |
| `tests/test_cli.py` | `test_one_command_produces_all_artifacts`（一条命令产出四件套） |
| `tests/test_traceability.py` | `test_every_value_traces_to_all_sources`（四处出现 → 4 条出处） |
| `tests/test_corpus.py` | `test_twenty_orders_with_planted_defects` |
| `tests/test_conflicts.py` | `test_all_planted_conflicts_detected_and_never_silently_merged` |
| `tests/test_missing_items.py` | `test_all_planted_omissions_appear_in_missing_list` |
| `tests/test_compare_page.py` | `test_page_is_self_contained_and_shows_excerpts` |
| `tests/test_docs.py` | `test_item_table_and_rules_are_generated_from_the_data_table` |
| `tests/test_scoring_portable.py` | `test_scorer_runs_on_a_foreign_bundle` |

---

## 7. 发单方抽查时怎么用（验收标准 #8）

把对方的资料按第 2 节的 JSON 约定准备成 bundle，标准结果按 `fixtures/gold/orders/ord01.yaml`
的格式写（或直接给 JSON），然后：

```bash
$PY -m pcb_requirement_merge merge --in <对方资料目录> --out Temp/foreign
$PY -m pcb_requirement_merge score --pred Temp/foreign/orders/<订单号> --gold <对方标准结果目录>
```

`score.py` 只读这两个入参，**不硬编码订单号、路径或本交付的目录结构，
也不 import 归并引擎**；订单按 `order_id` 配对，改名换目录不影响任何数字。
`tests/test_scoring_portable.py` 用「全部改名 + 换目录」证明了这一点，
`tests/test_criteria_08.py` 用一份完全不同来源的第三方语料跑了同一套验收。

---

## 8. 已知限制（如实列出）

1. **不做原始文件识别**：输入是已抽取好的条目；从 Altium/CAD/PDF/手写图里抽条目属第 1–3 张单。
   本工具对「抽取质量」不作承诺——抽错的条目会被如实标成冲突或无法归一化，但不会自动修正。
2. **要求项表是 11 项固定集合**：客户如果有表外的要求项（例如「盲埋孔」「碳油」），
   需要先在 `items.py` 的 `REQUIREMENT_ITEMS` 里加一行（文档与测试会自动跟着变），
   代码里没有「任意新增项自动识别」的能力。
3. **归一化覆盖有限写法**：单位支持 mm / mil / oz / µm / Ω / 层 及常见中英文别名；
   表外的写法（例如 `1/16"`、`2.5 thou` 之外的英制分数）会被判为「无法归一化」交人工，不会猜。
4. **覆盖只认显式依据**：`supersedes` 字段或邮件原文的「以本邮件为准」字样。
   如果客户只在电话里口头改过、资料里没有任何依据，本工具只能报冲突——这是刻意的。
5. **「未提及」只覆盖必确认集合**：验收标准、特殊工艺是可选项，不做未提及判断；
   该集合按 PCB 常见要求项（单子举例的层数/板厚/铜厚/板材/表面处理/阻焊字符颜色/阻抗/公差/验收标准）拟定，
   可按客户实际情况调整 `required` 标记。
6. **模拟数据不代表真实分布**：20 个订单是自拟样例，埋点类型按单子点名的五类各埋了实例，
   但真实客户的资料噪声（OCR 错字、扫描件糊字、表格串行）远多于样例，
   **23.84% 的复核占比是这份样例上的数字，不能当成客户真实资料的预期值**。
7. **对照页只用原文摘录，不使用截图**：单子允许二选一。
   若验收方坚持要求截图，需要额外提供图源，本单不含（本流水线全程不读取、不生成任何图片）。
8. **Excel 用标准库生成**：为了在没有 openpyxl 的离线机器上也能导出，xlsx 由 `zipfile` 直接写 OOXML，
   只含数据与表头样式，不含公式、图表、合并单元格。用 Excel / LibreOffice / WPS 均可正常打开。
9. **性能未做生产承诺**：本单没有性能指标，本交付也不声称任何生产环境吞吐数字。
