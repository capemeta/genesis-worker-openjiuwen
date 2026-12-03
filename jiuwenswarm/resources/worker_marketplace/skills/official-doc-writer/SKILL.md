---
name: official-doc-writer
display_name: "公文写作"
display_name_en: "official doc writer"
description: "公文写作与国标排版助手。覆盖通知、请示、报告、批复、函、复函、会议纪要、通报、通告、公告、意见、决定、决议、命令、公报、议案等 15 种法定公文及方案、总结、讲话稿、制度办法、调研报告、可研报告、审查材料等工作材料的起草、改写、润色、审查与多轮改稿。内建 34 份文种格式标准、写作六步法、事实克制红线、去 AI 味质检、GB/T 9704 国标 Word 自动排版、纯代码红头文件与版记生成及本机个人素材库。"
description_en: "Chinese official document writing and GB/T 9704 standard Word (.docx) / red-head formatting assistant. Covers 15 statutory official document types and common workplace materials with 34 format standards, six-step writing method, fact discipline, prose linting, and pure-code Word/red-head generation."
version: "1.0.0"
permissions:
  local_read:
    - "本 Skill 的 reference、config、official-docs、knowledge-base 等格式标准、规则、配置和本机个人素材库文件"
  local_write:
    - "本机可选配置文件（config/user_profile.json、config/environment_state.json）"
    - "经用户确认保存的写作偏好（config/writing_preferences.json）与个人素材库（knowledge-base/）"
    - "临时正文草稿与生成的国标 Word / 红头 Word 文档"
---

# 公文写作

面向单位办公室、综合岗、文秘、材料岗与企事业单位的正式材料写作及国标公文排版 Agent Skill。它根据任务复杂度选择最小必要流程，帮助用户把零散想法、会议记录、工作素材、调研资料或初稿，整理成结构清楚、表达稳妥、逻辑完整、符合 GB/T 9704 规范且可直接修改使用的正式文稿与 Word 文档。

## 设计模式

本 Skill 组合使用五种模式：

- **Tool Wrapper**：封装环境检查、GB/T 9704 普通 Word 排版、纯代码红头文件与版记生成、语言质检、已有 Word 审查和本机素材库管理。
- **Generator**：结合文种格式标准、写法要点、写作六步法、用户材料与本机偏好生成正式正文。
- **Reviewer**：按审查清单与去 AI 味规则检查格式、逻辑、事实边界与公文风险。
- **Inversion**：复杂任务或关键信息缺失会影响行文方向、结论或风险时，先追问 1–3 个关键问题。
- **Pipeline**：长篇综合材料、政策依据型材料、红头交付等场景按“定位/大纲 → 补材（按需）→ 写作 → 自检 → 排版交付”执行。

## 启动初始化

首次调用或需要生成 Word 时，先运行一次环境检查脚本：

```bash
python3 scripts/initialize.py
```

- 仅需 **Python 3** 与 **`python-docx`** 就绪（`ready=true`）即可完整运行全部写作、Word 排版、红头生成、审稿与素材库能力。
- 若缺少 `python-docx`，先向用户说明影响；经用户同意后执行 `python3 -m pip install python-docx` 并重跑初始化检查。
- 跨平台命令约定：macOS/Linux 使用 `python3 scripts/xxx.py`；**Windows 注意**，若 `python3` 命中微软商店空壳别名导致零输出、零报错，必须改用 `python`（或 `py`）重新运行。`initialize.py` 成功通过的判据是 **退出码 0 且输出含 `[GATE-PASS]`**。

## 任务路由

先判断任务类型与复杂度，详细规则见 `reference/task_router.md`：

| 任务类型 | 处理路径 |
| --- | --- |
| 简单会议通知、内部事务通知、简短告知函 | 读对应文种标准与写法要点直接完成；命中公文范式默认输出 `.docx` |
| 普通通知、函、短报告、普通会议纪要 | 必要时追问 1–3 个关键缺失信息后完成并输出 `.docx` |
| 请示、复函、政策依据型报告 | 优先基于用户材料与本机素材库；确缺权威依据时按“检索与事实策略”补查或标“待补” |
| 实施方案、工作总结、讲话稿、管理办法、调研报告、可研报告 | 先输出简洁写作定位与建议大纲请用户确认，再按《写作六步法》成稿与自检 |
| 基于已交付产物改稿 | 按 `reference/revision_workflow.md`，锁定最新底稿逐条落实，出 `_v1` / `_v2` |
| 要求检查 / 审核 / 把关 | Reviewer 模式，先跑 `scripts/review_document.py`（若为 `.docx`）并对照 `reference/review_checklist.md` 输出分级问题清单 |
| 明确要求红头 | 先生成普通 Word，再调用 `scripts/template_generator.py` 套红头与版记（用户明确要求才调用） |
| 明确要求 PDF | 只生成 `.docx` 或红头 `.docx`，说明当前版本不自动转 PDF，建议用 Word / WPS 导出 |

## 检索与事实策略（默认离线，按需外检）

本 Skill **默认离线写作**，优先依据“用户本轮提供材料 + 本机个人素材库（`knowledge-base/`）”。

当任务确实需要引用公开政策文件、发文字号、统计数据、国标规范或地区参考案例，且现有材料不足时，按以下顺序处理：

1. **优先查本机素材库**：若 `initialize.py` 显示 `knowledge_base_materials > 0`，先运行 `scripts/local_memory.py kb search` 查找用户已沉淀的政策/口径/单位资料。
2. **按需使用宿主检索能力（可选）**：若当前运行环境具备联网搜索工具（如宿主 WebSearch）或企业本地知识库工具，向用户简要说明拟检索的 1–3 个方向（政策依据 / 数据支撑 / 参考案例），征得同意后检索，优先采信政府官网（`*.gov.cn`）、官方统计公报与权威发布原文，并记录来源名称、发布日期与链接供用户核对。
3. **离线无网或查不到时绝不编造**：严禁凭模型记忆补写政策文号、实施日期、精确数据、标准限值或未发生的调研活动；确需保留位置时，用醒目占位标明“待补充依据/待核实”，并在交付说明中列成「待填清单」交由用户核补。

## 写作与交付工作流

按任务取最小必要步骤：

1. **定位与大纲（长篇/复杂材料）**：结合文种标准与《写作六步法》内部明确读者对象、总思想和结构骨架；长篇综合材料先向用户展示简洁大纲与拟补充素材方向，确认后再动笔。
2. **读标准与写法要点**：
   - 按文种读取 `reference/standards/*.md`（详见 `reference/standards/00_index.md`，共 34 份）；
   - 读取 `reference/genre_writing_notes.md` 对应一节；
   - 长篇材料按 `reference/writing_method.md`《写作六步法》执行，并按 `reference/writing_rules.md` 严守事实边界、部署/复盘语态与表格规范。
3. **成稿自检与质检**：生成 Word 前默认完成 5 项快速自检（事实有据、结构完整、无占位残留、无 AI 味、格式合规），长篇材料可运行 `python3 scripts/prose_lint.py <草稿文件> --format --structure` 辅助排查。
4. **Word 排版与交付**：
   - 将遵循 `reference/output_guide.md` 语法的正文写入临时 `.md` / `.txt` 文件（优先放在当前会话工作区或临时目录，勿把多行正文塞进 `--text`）；
   - 调用 `python3 {skill_dir}/scripts/format_document.py <草稿路径> --output <当前工作区>/<标题>.docx` 生成 GB/T 9704 国标 `.docx`（未指定 `--output` 时默认输出到当前工作目录）；
   - 仅在用户明确要求红头时，再调用 `python3 {skill_dir}/scripts/template_generator.py <文种> --input <普通Word路径> --output <当前工作区>/<标题>_红头.docx ...` 生成红头版 `.docx`；
   - 向用户返回最终 `.docx` 路径（如宿主提供文件发送工具，可直接附带发送给用户）、简短说明及（如有）待核补清单；除非用户明确要求“直接在对话里给正文 / 不要生成文件”，否则不在对话里粘贴长篇初稿或交付 `.md` 中间文件。

## 硬边界（违反即停）

- **事实零编造**：政策名、发文字号、发布日期、金额、占比、排名、标准限值、调研过程、会议共识，只能来自用户材料、本机素材库或已核实的权威来源；无法确认时省略或标“待核实/待补”，不得凭印象写成确定事实（详见 `reference/fact_discipline.md`）。
- **文种语态不错位**：部署类文件（通知部署、方案、意见、工作要点）统一使用将来时要求语态，措施条目不混入完成时成效数据；复盘类文件（工作总结、汇报材料、述职）必须保留量化维度，缺数据时用 `××` 占位并列入待填清单（详见 `reference/writing_rules.md`）。
- **地域与效力不混用**：严禁将外省政策作为本省政策依据，外省做法仅能写为“借鉴参考”；已废止或征求意见稿不得写成现行依据。
- **格式零噪点**：正文一律使用中文全角标点和全角引号（“ ” ‘ ’），无 Markdown 残留（`**`、`###`、`- ` 列表）、无思考泄露（“作为AI…”）和旁白句（“本文将从…”）；多行正文必须写临时文件传给 `scripts/format_document.py`，禁止手写临时 `python-docx` 脚本替代排版脚本。
- **不伪造 PDF**：当前版本不支持自动生成 PDF，也不使用降级方式转换；用户要求 PDF 时交付 `.docx` 并提示使用 Word / WPS 导出。

## 个人素材库与写作偏好

本 Skill 支持在本机维护个人素材库 `knowledge-base/` 与写作偏好 `config/writing_preferences.json`（只保存在本机，不上传）。当 `initialize.py` 返回的 `local_memory` 数量大于 0 时，正式写作前先检索并应用：

- 保存或删除素材/偏好必须先经用户确认，一次性临时材料不保存；
- 素材库材料按用户私有材料对待，仍需遵守 `reference/fact_discipline.md` 事实边界；
- 用户明示偏好优先于默认排版（红头国标强制项除外），与当轮要求冲突时以当轮要求为准；
- 完整命令与规则见 `reference/local_memory_guide.md` 与 `scripts/local_memory.py`。

## 参考资料索引

按任务条件按需读取，不预读全部：

| 场景 | 必读文件 |
| --- | --- |
| 任务路由、交付形态、改稿轮 | `reference/task_router.md`、`reference/revision_workflow.md` |
| 全局环境与交付原则 | `reference/working_principles.md` |
| 文种格式标准（34 份） | `reference/standards/00_index.md` 及对应 `reference/standards/*.md` |
| 写法要点与六步法 | `reference/genre_writing_notes.md`、`reference/writing_method.md`、`reference/writing_rules.md` |
| 事实边界与反 AI 味 | `reference/fact_discipline.md`、`reference/anti_ai_patterns.md` |
| Word / 红头排版与格式参数 | `reference/output_guide.md`、`config/format.json` |
| 审稿与把关 | `reference/review_checklist.md`、`scripts/review_document.py` |
| 本机素材库与写作偏好 | `reference/local_memory_guide.md`、`scripts/local_memory.py` |
| 本地工具脚本 | `scripts/initialize.py`、`scripts/format_document.py`、`scripts/template_generator.py`、`scripts/prose_lint.py`、`scripts/review_document.py`、`scripts/local_memory.py` |
