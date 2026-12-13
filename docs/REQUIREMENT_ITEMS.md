# 要求项清单（REQUIREMENT_ITEMS）

> 本文件由 `pcb_requirement_merge.items.items_document()` 从代码内的 `REQUIREMENT_ITEMS` 数据表**自动生成**。
> 不要手工编辑：改表即改文档，`tests/test_docs.py` 会逐行比对两者是否一致。

共 11 个要求项，其中 9 项属于「必确认集合」
（全部资料都没提到时进入 `missing[]`「未提及」清单）。

## 1. 总表

| item_key | 中文名 | 英文名 | 显示单位 | 取值规则（value_pattern） | 归一化（canonicalizer） | 必确认 |
| --- | --- | --- | --- | --- | --- | --- |
| `layer_count` | 层数 | Layer count | `层` | `^(?:层数\|总层数\|Layers?)?\s*[:：=]?\s*(?:L)?\s*(\d{1,2})\s*(?:L\|层\|层板\|layers?)?$` | 整数微单位（μm / 微欧 / 千分之一 mm） | 是 |
| `board_thickness` | 板厚 | Board thickness | `mm` | `^(?:板厚\|成品板厚\|厚度\|thickness\|T)?\s*[:：=]?\s*(\d+(?:\.\d+)?)\s*(mm\|毫米\|mil\|mils\|thou)?$` | 整数微单位（μm / 微欧 / 千分之一 mm） | 是 |
| `copper_thickness` | 铜厚 | Copper thickness | `oz` | `^(?:铜厚\|完成铜厚\|外层铜厚\|成品铜厚\|copper)?\s*[:：=]?\s*(\d+(?:\.\d+)?)\s*(oz\|OZ\|盎司\|um\|µm\|μm\|微米)$` | 整数微单位（μm / 微欧 / 千分之一 mm） | 是 |
| `material` | 板材 | Base material | `-` | `^(?:环氧玻纤\|板材\|基材\|材料\|material\|base\s*material\|laminate)?\s*[:：=]?\s*(FR-?4(\s*Tg\s*170)?\|高\s*Tg\s*170\|ALU(?:MINUM)?\|铝基板\|ROGERS\s*4350)\s*(?:基材\|板材)?$` | 枚举 token（查 `choices` 表） | 是 |
| `surface_finish` | 表面处理 | Surface finish | `-` | `^(?:表面处理\|表面工艺\|工艺\|finish\|surface\s*finish\|plating)?\s*[:：=]?\s*(HASL\s*\(LF\)\|HASL\|HALT\|喷锡\|有铅喷锡\|无铅喷锡\|无铅\|LFHASL\|ENIG\|沉金\|化学沉金\|化金\|OSP\|抗氧化\|化学银\|化学沉银\|沉银\|Immersion\s*Silver\|化学锡\|化学沉锡\|沉锡\|Immersion\s*Tin)$` | 枚举 token（查 `choices` 表） | 是 |
| `solder_mask_color` | 阻焊颜色 | Solder mask colour | `-` | `^(?:阻焊颜色\|阻焊油\|阻焊\|solder\s*mask\s*colour\|solder\s*mask)?\s*[:：=]?\s*(绿色\|黑色\|蓝色\|红色\|白色\|绿\|黑\|蓝\|红\|白\|green\|black\|blue\|red\|white)\s*(?:阻焊)?$` | 枚举 token（查 `choices` 表） | 是 |
| `silk_color` | 字符颜色 | Silkscreen colour | `-` | `^(?:字符\|字符颜色\|丝印\|丝印颜色\|silkscreen\|legend)?\s*[:：=]?\s*(白色\|黑色\|黄色\|白\|黑\|黄\|white\|black\|yellow)\s*(?:字符\|丝印)?$` | 枚举 token（查 `choices` 表） | 是 |
| `impedance` | 阻抗 | Controlled impedance | `Ω` | `^(?:阻抗\|特性阻抗\|阻抗控制\|impedance)?\s*[:：=]?\s*(\d+(?:\.\d+)?)\s*(Ω\|ohm\|ohms\|欧姆\|欧\|R)?$` | 整数微单位（μm / 微欧 / 千分之一 mm） | 是 |
| `tolerance` | 公差 | Dimension tolerance | `mm` | `^(?:公差\|外形公差\|尺寸公差\|tolerance)?\s*[:：=]?\s*(?:±\|\+/-\|\+-\|-)?\s*(\d+(?:\.\d+)?)\s*(mm\|毫米)?$` | 整数微单位（μm / 微欧 / 千分之一 mm） | 是 |
| `acceptance_standard` | 验收标准 | Acceptance standard | `-` | `^(IPC-?A-?600\s*(?:Class\s*)?[23]\|Class\s*[23]\|IPC-?6012\s*(?:Class\s*)?[23])$` | 枚举 token（查 `choices` 表） | 否 |
| `special_process` | 特殊工艺 | Special process | `-` | `^[\w\u4e00-\u9fff][\w\u4e00-\u9fff\s\-/，、（）()]*$` | 枚举 token（查 `choices` 表） | 否 |

## 2. 中文别名（同一要求项在图纸 / PDF / 邮件 / 手写里的常见写法）

| item_key | 别名 |
| --- | --- |
| `layer_count` | 层数、总层数、层、Layers、layer count、L、layer |
| `board_thickness` | 板厚、成品板厚、厚度、thickness、board thickness、T |
| `copper_thickness` | 铜厚、完成铜厚、外层铜厚、成品铜厚、copper、copper thickness、oz、Cu |
| `material` | 板材、基材、材料、material、base material、laminate |
| `surface_finish` | 表面处理、表面工艺、工艺、finish、surface finish、plating |
| `solder_mask_color` | 阻焊、阻焊颜色、阻焊油、solder mask、solder mask colour、soldermask |
| `silk_color` | 字符、字符颜色、丝印、silkscreen、legend、silk |
| `impedance` | 阻抗、特性阻抗、阻抗控制、impedance、Z、single-ended impedance |
| `tolerance` | 公差、外形公差、尺寸公差、tolerance、± |
| `acceptance_standard` | 验收标准、验收、检验标准、acceptance、acceptance standard、IPC |
| `special_process` | 特殊工艺、特殊要求、工艺要求、special process、note |

## 3. 枚举取值范围

| item_key | 归一化取值（token） | 中文标签 |
| --- | --- | --- |
| `material` | `FR4` | FR-4 环氧玻纤 |
| `material` | `FR4_TG170` | FR-4 高 Tg170 |
| `material` | `ALUMINUM` | 铝基板 |
| `material` | `ROGERS4350` | Rogers 4350 高频板 |
| `surface_finish` | `HASL` | 喷锡（有铅） |
| `surface_finish` | `HASL_LEADFREE` | 无铅喷锡 |
| `surface_finish` | `ENIG` | 化学沉金 |
| `surface_finish` | `OSP` | OSP 抗氧化 |
| `surface_finish` | `IMMERSION_SILVER` | 化学沉银 |
| `surface_finish` | `IMMERSION_TIN` | 化学沉锡 |
| `solder_mask_color` | `green` | 绿色 |
| `solder_mask_color` | `black` | 黑色 |
| `solder_mask_color` | `blue` | 蓝色 |
| `solder_mask_color` | `red` | 红色 |
| `solder_mask_color` | `white` | 白色 |
| `silk_color` | `white` | 白色 |
| `silk_color` | `black` | 黑色 |
| `silk_color` | `yellow` | 黄色 |
| `acceptance_standard` | `IPC_A_600_CLASS2` | IPC-A-600 Class 2 |
| `acceptance_standard` | `IPC_A_600_CLASS3` | IPC-A-600 Class 3 |
| `acceptance_standard` | `IPC_6012_CLASS2` | IPC-6012 Class 2 |

## 4. 不做「未提及」判断的要求项

以下要求项不要求客户在资料中写明，因此**全部资料都没提到时也不进 `missing[]`**：

| item_key | 中文名 | 人工动作 |
| --- | --- | --- |
| `acceptance_standard` | 验收标准 | 确认客户是否接受我司默认验收标准（IPC-A-600 Class 2） |
| `special_process` | 特殊工艺 | 确认是否还有其他特殊工艺要求 |

## 5. 单位与整数微单位（为什么不比较浮点数）

* 数字化取值一律归一为 **整数微单位**（`units.py`），比较时只比较整数，
  绝不使用浮点相等（`1.6` 与 `1.60` 用浮点比较是安全的，但 `0.1+0.2 != 0.3` 说明浮点
  相等本身不可靠；整数比较没有这个问题）。
* 换算表：`mm` / `Ω` / `层` = 1000000 微单位；`oz` 铜厚 = 34500 微米 = 1 oz；
  板厚在 `mil` 下按 1 mil = 25400 纳米尺度换算（保留 3 位小数精度）。
* 单位换算完成后，**单位桶**（`unit_bucket`）才决定两条条目是否可比：
  归一成功 → `canonical:<item_key>`；单位无法识别 → `raw:<item_key>:<原文单位>`，
  此时两条条目**不会**被当成同一个值，而是各自进候选、交人工判断。
