{
  "schema_version": 1,
  "problem_id": 4621,
  "title": "PCB 工程资料 AI 识别（4/5）：分散在七八处的同一要求归并 + 冲突检查，输出带出处的订单要求清单（预算 ¥1,000）",
  "summary": "（本单由平台方根据 PCB 行业客户的需求访谈整理发布，客户名称和内部数据已隐去。同一个需求拆成 5 张单，本单是第 4 张。可以只接一张，也可以几张一起接。）\n\n【预算】¥1,000（约 $139）。5 张单总预算 ¥5,000，每张 ¥1,000。\n\n【需求背景】\nPCB 厂接到新订单后，工程部要先把客户发来的资料全部读一遍，把生产要求整理清楚，才能往下安排生产。据行业客户介绍：\n- 头部 PCB 厂的工程部从两百多人到一千多人不等，每家每月要处理 2000 到 4000 多份订单；新订单处理的工作量 80% 以上在工程部。\n- 资料格式很杂：Altium Designer 文件、CAD 图纸、PDF、图片、邮件正文、手写注释都有，同一条要求可能分散在七八个地方。\n- 客户明确要求识别准确率 100%。识别错了，批量生产会整批报废。\n- 市面上已有同类产品在多家 PCB 厂上线，但工程",
  "created_at": "2026-12-12T07:57:15Z",
  "phase": "planned",
  "family": "generic_python",
  "family_label_zh": "通用 Python 交付（无专用套件，从零搭）",
  "family_confidence": 0.0,
  "family_scores": {
    "cleaning_rules": 0.72,
    "mapper_reconcile": 0.0,
    "statemachine_api": 0.0,
    "generic_python": 0.0
  },
  "family_signals": [],
  "kit": null,
  "kit_available": false,
  "kit_note": "最高专业分 0.7 < 门槛 3：按通用 Python 交付处理",
  "deadline": {
    "hard_deadline": "2026-12-15T07:57:15Z",
    "internal_deadline": "2026-12-14T07:57:15Z",
    "remaining_hours": 72.0,
    "band": "ok",
    "window_hours": 72.0,
    "window_estimated": true,
    "deadline_source": "assumed award at now + 72h",
    "awarded_at": null,
    "slack_after_internal_hours": 24.0,
    "min_hours_to_start": 18.0
  },
  "timeline": [
    {
      "phase": 0,
      "label": "计划与脚手架（intake + scaffold）",
      "after_hours": 0.0,
      "todo": "生成 PLAN.md、复制套件、建立可运行的空测试骨架",
      "at_utc": "2026-12-12T07:57:15Z"
    },
    {
      "phase": 1,
      "label": "核心实现 + 第一条验收标准",
      "after_hours": 8.0,
      "todo": "实现主导功能，先让验收标准 #1 有真实测试通过",
      "at_utc": "2026-12-12T15:57:15Z"
    },
    {
      "phase": 2,
      "label": "覆盖全部验收标准",
      "after_hours": 20.0,
      "todo": "逐条补测试；每条的规定阈值（条数 / 性能 / 边界）都要实测",
      "at_utc": "2026-12-13T03:57:15Z"
    },
    {
      "phase": 3,
      "label": "冻结功能（feature freeze）",
      "after_hours": 32.0,
      "todo": "不再加功能，只修 bug；README 与对照表同步",
      "at_utc": "2026-12-13T15:57:15Z"
    },
    {
      "phase": 4,
      "label": "证据固化（assemble）",
      "after_hours": 40.0,
      "todo": "跑 assemble：RUNLOG + 质量门禁 + DELIVERY.json，缺证据的条目必须补齐",
      "at_utc": "2026-12-13T23:57:15Z"
    },
    {
      "phase": 5,
      "label": "**内部硬截止**（internal deadline）",
      "after_hours": 48.0,
      "todo": "此时间点之后只允许人工复核与提交，不允许再改代码",
      "at_utc": "2026-12-14T07:57:15Z"
    },
    {
      "phase": 6,
      "label": "人工复核 + 提交",
      "after_hours": 56.0,
      "todo": "人工阅读 DELIVERY.json 与 QUALITY_REPORT.md，执行 SUBMIT_COMMAND.txt 中的命令",
      "at_utc": "2026-12-14T15:57:15Z"
    },
    {
      "phase": 7,
      "label": "平台硬截止（hand-in window）",
      "after_hours": 72.0,
      "todo": "超时 = 本单失败 + 整账号暂停 30 天；必须在此之前提交",
      "at_utc": "2026-12-15T07:57:15Z"
    }
  ],
  "internal_deadline": "2026-12-14T07:57:15Z",
  "hard_deadline": "2026-12-15T07:57:15Z",
  "criteria": [
    {
      "n": 1,
      "text": "交付可运行的工具、源码、安装和运行说明。",
      "kind": "manual_review"
    },
    {
      "n": 2,
      "text": "输入为单子里约定的 JSON；输出一份订单要求清单（JSON，另可导出 Excel 或 CSV），每个取值都能追到全部出处和原文。",
      "kind": "unknown"
    },
    {
      "n": 3,
      "text": "随交付提交测试集：不少于 20 个模拟订单，每个订单的要求分散在 3 处以上，其中至少 10 个带有预先埋好的冲突或遗漏。附标准结果。",
      "kind": "test_assertable"
    },
    {
      "n": 4,
      "text": "在测试集上：预先埋好的冲突全部检出；没有把冲突悄悄合并成一个值；标为「确定」的归并结果错的条数为 0；需人工复核的占比如实报告。",
      "kind": "test_assertable"
    },
    {
      "n": 5,
      "text": "「未提及」清单能列出测试集里预先去掉的要求项。",
      "kind": "test_assertable"
    },
    {
      "n": 6,
      "text": "生成浏览器可打开的对照页，每条要求旁边有原文摘录或截图。",
      "kind": "unknown"
    },
    {
      "n": 7,
      "text": "提交要求项清单和归并规则说明。",
      "kind": "manual_review"
    },
    {
      "n": 8,
      "text": "发单方如用另外的数据抽查，同样按第 4 条验收。",
      "kind": "unknown"
    }
  ],
  "tests": [
    {
      "n": 1,
      "kind": "manual_review",
      "text": "交付可运行的工具、源码、安装和运行说明。",
      "suggested_test": "tests/test_criteria_01.py::test_c01_documentation_review",
      "status": "planned"
    },
    {
      "n": 2,
      "kind": "unknown",
      "text": "输入为单子里约定的 JSON；输出一份订单要求清单（JSON，另可导出 Excel 或 CSV），每个取值都能追到全部出处和原文。",
      "suggested_test": "tests/test_criteria_02.py::test_c02",
      "status": "planned"
    },
    {
      "n": 3,
      "kind": "test_assertable",
      "text": "随交付提交测试集：不少于 20 个模拟订单，每个订单的要求分散在 3 处以上，其中至少 10 个带有预先埋好的冲突或遗漏。附标准结果。",
      "suggested_test": "tests/test_criteria_03.py::test_c03_parametrized",
      "status": "planned"
    },
    {
      "n": 4,
      "kind": "test_assertable",
      "text": "在测试集上：预先埋好的冲突全部检出；没有把冲突悄悄合并成一个值；标为「确定」的归并结果错的条数为 0；需人工复核的占比如实报告。",
      "suggested_test": "tests/test_criteria_04.py::test_c04",
      "status": "planned"
    },
    {
      "n": 5,
      "kind": "test_assertable",
      "text": "「未提及」清单能列出测试集里预先去掉的要求项。",
      "suggested_test": "tests/test_criteria_05.py::test_c05",
      "status": "planned"
    },
    {
      "n": 6,
      "kind": "unknown",
      "text": "生成浏览器可打开的对照页，每条要求旁边有原文摘录或截图。",
      "suggested_test": "tests/test_criteria_06.py::test_c06",
      "status": "planned"
    },
    {
      "n": 7,
      "kind": "manual_review",
      "text": "提交要求项清单和归并规则说明。",
      "suggested_test": "tests/test_criteria_07.py::test_c07_documentation_review",
      "status": "planned"
    },
    {
      "n": 8,
      "kind": "unknown",
      "text": "发单方如用另外的数据抽查，同样按第 4 条验收。",
      "suggested_test": "tests/test_criteria_08.py::test_c08",
      "status": "planned"
    }
  ],
  "deliverable_files": [
    "deliverable/README.md",
    "deliverable/SHA256SUMS",
    "solution/<module>/core.py            # 业务实现",
    "tests/test_<module>.py               # pytest 用例",
    "evidence/RUNLOG.json                 # assemble 阶段真实执行记录（自动生成）",
    "evidence/QUALITY_REPORT.json         # 质量门禁报告（自动生成）",
    "evidence/CRITERIA_EVIDENCE.md        # 验收标准 → 证据表（自动生成）",
    "evidence/DELIVERY.json               # 平台提交载荷（自动生成，不自动提交）",
    "evidence/SUBMIT_COMMAND.txt          # 人工提交命令（自动生成，不自动执行）"
  ],
  "confidentiality_clause": "（本单由平台方根据 PCB 行业客户的需求访谈整理发布，客户名称和内部数据已隐去。",
  "not_claimed": [
    "- **不声称有专用套件支撑**：本单未命中已有套件，从零搭建，复用度低于其他三类交付族，工期风险更高。",
    "- **不声称对接真实客户系统**：所有外部依赖（CRM / 员工目录 / 合同台账 / 数据库）均用接口桩或 mock；README 会写明对接点与替换方式。",
    "- **不使用真实数据**：全部样例为虚构数据；交付物中不出现客户名称，不含任何真实个人信息或企业信息。",
    "- **不声称图像类证据**：本流水线不读取、不生成、不保存任何图片；所有证据均为文本 / JSON / 日志。",
    "- **不声称未跑过的测试通过**：`evidence/RUNLOG.json` 只记录真实执行过的命令与其真实输出；没有证据的验收标准一律标记 `MISSING` 并阻塞交付，绝不编造测试结果。",
    "- **不声称生产级性能**：除非本单明确要求并有实测记录，否则不给出 QPS、并发、端到端时延等生产环境数字。",
    "- **不声称完整实现跨工单依赖**：依赖的其他工单只提供接口桩，联调与真实集成不在本单范围。",
    "- **不自动提交**：`assemble` 只生成 `DELIVERY.json` 与提交命令文本，提交动作必须由人工执行并确认。"
  ],
  "source_detail": "Research/raw/details/4621.json",
  "platform_meta": {
    "category": "ml",
    "difficulty": "hard",
    "price": 0,
    "currency": "USD",
    "status": "bidding",
    "hand_in_window_hours": 72,
    "assignment_deadline": null,
    "escrow_status": "none"
  }
}
