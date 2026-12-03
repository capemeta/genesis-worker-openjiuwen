# 公文写作（official-doc-writer）

面向单位办公室、综合岗、文秘、材料岗与企事业单位的正式材料写作及国标公文排版 Agent Skill。仅需 Python 3 与 `python-docx`，即可使用全部公文格式标准、写作方法论、审稿质检、GB/T 9704 国标 Word 排版、纯代码红头文件生成和本机个人素材库能力。

## 核心能力

- **34 份文种格式标准（`reference/standards/`）**：覆盖 15 种法定公文（决议、决定、命令、公报、公告、通告、意见、通知、通报、报告、请示、批复、议案、函、纪要）、常用复函/提醒函、事务文书（说明、申请、公示、采购公告）以及 8 类工作材料（实施方案、工作总结、讲话稿、制度办法、调研报告、可研报告、审查材料、AI算力材料），另附可选常用句式参考 `99_expressions.md`。
- **完整写作方法与质量规范（`reference/`）**：包含《写作六步法》、按文种写法要点、事实克制红线、部署/复盘语态规范、去 AI 味检查与公文审查清单。
- **GB/T 9704 国标 Word 排版（`scripts/format_document.py`）**：将结构化 Markdown 文本自动排版为标准 `.docx`，支持方正小标宋简体二号标题、仿宋_GB2312 三号正文（28 磅固定行距）、黑体/楷体各级标题、Times New Roman 数字字母、附件清单对齐、国标页码，以及 Markdown 表格与宽表自动切换横向 A4 页面。
- **纯代码红头与版记生成（`scripts/template_generator.py`）**：不依赖外部 Word 模板，直接在普通 Word 基础上生成下行文、上行文（含签发人）、函件和会议纪要红头与国标版记。
- **语言质检与已有文档审查（`scripts/prose_lint.py`、`scripts/review_document.py`）**：扫描草稿中的 AI 味、思考泄露、旁白句、占位符和格式噪点；只读解析已有 `.docx` 格式结构并提取待核验高风险表述。
- **本机个人素材库与写作偏好（`scripts/local_memory.py`）**：在本机保存常用单位资料、政策文件、历史文稿和个人排版/表达偏好，不上传任何数据。
- **检索策略（默认离线、按需外检）**：优先基于用户提供材料和本机素材库写作；确需查证公开政策、权威数据或案例时，可由宿主自带的联网搜索或本地知识库补充，无法核实处明确标注“待补”。

## 环境依赖

仅需 Python 3（3.9+）与 `python-docx`：

```bash
pip3 install python-docx
```

> 字体说明：公文字体不随本 Skill 分发，也不作为初始化阻断项。Word 文档会自动写入国标公文字体名（方正小标宋简体、仿宋_GB2312、黑体、楷体_GB2312 等）；若打开端未安装对应字体，Word / WPS 会自动替换显示。

## 常用脚本示例

1. **环境检查（纯本地，不联网）**

```bash
python3 scripts/initialize.py
```

2. **生成国标普通 Word（`.docx`）**

```bash
python3 scripts/format_document.py official-docs/input/示例正文.md --output 示例正文.docx
```

3. **在普通 Word 基础上套红头与版记**

```bash
python3 scripts/template_generator.py 通知 \
  --input official-docs/output/示例正文.docx \
  --org "XX单位" \
  --doc-number "XX〔2026〕1号" \
  --output 示例正文-红头.docx
```

4. **草稿语言与格式质检**

```bash
python3 scripts/prose_lint.py official-docs/input/示例正文.md --format --structure
```

5. **审查已有 `.docx` 文档**

```bash
python3 scripts/review_document.py official-docs/input/待审稿件.docx
```

6. **管理本机个人素材库与写作偏好**

```bash
python3 scripts/local_memory.py kb list
python3 scripts/local_memory.py pref list
```

## 目录结构

```text
official-doc-writer/
├── SKILL.md                          # Agent Skill 主入口与工作流规范
├── README.md                         # 使用说明
├── config/
│   ├── format.json                   # GB/T 9704 国标公文排版参数
│   └── user_profile.json.example     # 常用单位/文号配置示例
├── reference/
│   ├── standards/                    # 34 份文种格式标准（00_index ~ 32 + 99_expressions）
│   ├── task_router.md                # 任务路由与交付形态
│   ├── working_principles.md         # 全局工作原则
│   ├── writing_method.md             # 写作六步法
│   ├── writing_rules.md              # 写作规则、语态与自检
│   ├── genre_writing_notes.md        # 按文种写法要点
│   ├── fact_discipline.md            # 事实克制边界
│   ├── anti_ai_patterns.md           # 去 AI 味与政治表述检查
│   ├── review_checklist.md           # 公文审查清单
│   ├── output_guide.md               # Word 与红头输出详细指南
│   ├── revision_workflow.md          # 多轮改稿工作流
│   └── local_memory_guide.md         # 本机素材库与写作偏好指南
└── scripts/
    ├── initialize.py                 # 纯本地环境检查与配置初始化
    ├── format_document.py            # GB/T 9704 国标 Word 生成器
    ├── template_generator.py         # 纯代码红头文件与版记生成器
    ├── prose_lint.py                 # 语言与格式静态质检
    ├── review_document.py            # 已有 Word 文档只读审查
    └── local_memory.py               # 本机个人素材库与偏好管理
```
