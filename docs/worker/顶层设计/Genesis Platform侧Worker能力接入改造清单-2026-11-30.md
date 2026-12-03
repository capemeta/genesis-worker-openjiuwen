# Genesis Platform 侧 Worker 能力接入改造清单

> 日期：2026-11-30
>
> 配套顶层设计：[Genesis Worker与Platform能力接入设计-2026-11-30.md](./Genesis%20Worker与Platform能力接入设计-2026-11-30.md)
>
> 适用仓库：`genesis-ai`（涵盖 `genesis-auth`、`genesis-ai-platform` 及管理端 `Studio`）。本清单用于指导 Platform 侧面向单内核 Genesis Worker 的模型网关、能力供给、MCP 代理授权与 Skill 分级改造。

## 1. 改造范围总览与明确非目标

基于「Worker 坚持单执行内核、Platform 作为企业模型与能力供给层、Assistant 承接纯云端企业问答」的顶层收敛，Platform 侧本轮改造边界清晰：

- **需要改造的 6 个方向**：
  1. **Auth 与桌面端准入（一期）**：统一桌面 OIDC 客户端、组织上下文与资源令牌校验；
  2. **企业模型网关暴露与统一核算（一期）**：暴露兼容 OpenAI 标准的可用模型目录 API 与模型推理调用 API，实现上游密钥零下发、额度管控及 `worker` 渠道统一核算；
  3. **企业知识库检索暴露（一期）**：接入 Platform 通用知识消费服务，通过 MCP 或 HTTP 检索证据并执行资料使用策略；
  4. **Skill 与套件跨端分级（二期核心）**：新增「适用端（`target_runtimes`）」模型、存量兜底、发布前静态体检、依赖 MCP 声明及 Worker 专属目录/下载/复核接口；
  5. **MCP 直连配置复制与企业托管网关**：可直连的远程服务通过 Studio 复制配置 JSON，由用户在 Worker 手动添加。需要内网访问、共享凭据或逐次治理的企业工具按需经网关发布；
  6. **受管 Agent / Workflow 工具化发布（远期按需）**：将不可下发的受管专家封装为远程 MCP Tool（Agent-as-a-Tool）。
- **本轮范围边界**：Worker 通过本地内核编排任务。桌面端直接提交 Platform Run、远程 Run 流式事件适配、双端审批同步和第二套 A2UI 协议均不纳入本轮。受管 Agent / Workflow 的 MCP 工具化保留在第 7 节，直接提交远程 Run 的长期定位见第 9 节待确认项。

**现有实现基础**。Auth 已有桌面公共客户端注册，Platform 已有租户模型目录、模型调用和用量统计、知识检索和原文鉴权、Skill 发布与 ZIP 导出、套件交付，以及 MCP 连接配置和发现修订。现有模型 HTTP 聊天入口为非流式业务接口，底层已有流式调用能力。现有知识库检索测试路由面向 Studio。以下改造复用这些服务与治理机制，新增 Worker 消费入口、授权及跨仓验收。

---

## 2. 模块一：Auth 与桌面端准入（一期）

**涉及工程与参考位置**：`genesis-auth/src/main/resources/application-local.yml`、`genesis-ai-platform/core/security/auth.py`

| 编号 | 改造项 | 具体要求 | 验收要点 |
| --- | --- | --- | --- |
| A-1 | 桌面 OIDC 公共客户端配置对齐 | 对齐 Auth 桌面注册 ID、Platform 渠道映射、开发和部署配置。使用系统浏览器、Authorization Code + PKCE `S256`，按 [RFC 8252](https://www.rfc-editor.org/rfc/rfc8252.html) 注册回调并校验 `state` 与 OIDC `nonce`。访问令牌由本机受信进程持有，需持久化的刷新令牌存系统凭据库，Auth 执行刷新令牌轮换。 | 系统浏览器登录和刷新成功，错误回调或状态被拒绝。Platform 根据已验证的令牌和客户端注册推导 `worker` 渠道，任意客户端头无法改变计量归属或权限。 |
| A-2 | 组织上下文校验与绑定 | Platform 从已验证的主体解析业务用户，并从权威租户成员关系确认组织上下文。请求中的 `org_id` 是选择器，服务端将其映射到授权的 `tenant_id`。现有 Bearer 请求绑定归属租户，多组织切换的成员关系来源与首期范围见第 9 节。启用切换时重新校验成员关系，刷新目录和组织资源上下文。 | 非成员、已移出成员及组织上下文不一致的请求被拒绝。启用切换时，旧组织的模型目录、令牌授权上下文与本地缓存不会串入新组织。 |
| A-3 | 远程 MCP / 网关资源令牌校验 | 模型网关与远程 MCP 各自校验 `issuer`、资源 `audience` 和最小 `scope`。MCP 发布 Protected Resource Metadata 与标准 `WWW-Authenticate` 挑战，客户端在授权和换票时按 [RFC 8707](https://www.rfc-editor.org/rfc/rfc8707.html) 传递规范资源 URI。网关调用下游时使用该下游的托管凭据，入站令牌仅用于网关授权。 | 资源发现及换票通过。错误或过期令牌返回 `401`，已认证但 scope 不足返回 `403`，模型与 MCP 令牌不可互用。参见 [MCP HTTP 授权规范](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization)。 |
| A-4 | 撤权与失效生效机制 | 短期访问令牌与服务端授权复核同时生效。每次新请求在准入时复核会话、用户、租户与对应资源的当前状态，登出撤销服务端会话及刷新授权。对已受理流式请求，联调前明确各撤权事件的中止条件和生效时限。 | 模型调用、知识检索、目录和技能复核在撤权生效后的首个新请求即被拒绝，包括沿用未过期令牌的请求。已受理流按约定结束或中止，终态可查询或审计。 |

---

## 3. 模块二：企业模型网关暴露与统一核算（一期）

**目标**：让连接企业的 Worker 直接消费组织分配的模型并纳入统一成本核算，同时做到**上游供应商 API Key 零下发**、与 Worker 本机个人模型（BYOK）清晰共存。接口设计采用 **OpenAI-Compatible 标准协议 + Genesis 身份/组织上下文**，将 Worker 端适配成本降到最低。

| 编号 | 改造项 | 具体要求 | 验收要点 |
| --- | --- | --- | --- |
| L-1 | 可用模型目录 API | 从同一获权模型集合提供兼容 `GET /v1/models` 的基础列表与 Worker 所需的组织目录元数据。目录项 `id` 与推理请求 `model` 使用同一稳定标识。元数据含展示名称、能力标签、默认推荐、合规承载等级和启停状态。 | Worker 按当前组织展示获权模型。已缓存的下线模型再次调用时被拒绝。 |
| L-2 | 兼容 OpenAI 的模型推理 API | 首期确认 Worker 实际使用的 `POST /v1/chat/completions` 请求、SSE 分片、Tool Calling、结束帧和错误契约。复用模型路由与流式调用服务，先核验资源令牌、组织、模型权限和配额，再由 Platform 注入上游密钥。`/v1/responses` 按需排期。 | Worker 无需上游密钥即可完成流式对话和工具参数拼接。验证流开始前的 HTTP 错误，以及开始后上游故障的终止行为。 |
| L-3 | 统一计量与成本核算 | 复用模型调用账目，按服务端生成的调用 ID 关联组织、用户、可信渠道、模型和可选会话引用，按物理调用记录并去重结算。区分上游实际用量、估算与待对账用量，覆盖断连、取消和上游缺少最终 `usage`。网关计量、运维日志与默认观测配置只保留必要元数据。 | Worker 与 Assistant 用量可区分。断连及重试可追溯，缺失用量可对账。检查计费、日志和默认观测输出无对话正文。参见 [OpenAI 流式用量契约](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)。 |
| L-4 | 配额管控与错误反馈 | 组织和用户硬额度在调用上游前原子预占，按受理上限控制请求，完成后结算实耗或保留待对账金额。失败、取消及进程退出有可恢复的结算或释放路径。配额耗尽、限流、模型停用分别返回稳定错误码。 | 并发请求无法突破硬额度。额度耗尽、限流与模型停用在 Worker 有明确提示，用户可选择符合当前资料策略的其他模型。 |

---

## 4. 模块三：企业知识库检索能力暴露（一期）

**契约归属**。Platform 提供面向获授权客户端的通用知识消费服务。HTTP 和 MCP 均为正式接入方式，复用同一准入、检索、证据复核和审计。协议字段、版本语义和错误见 [Platform 知识消费接口设计](<../../../../genesis-ai/doc/design/Platform 知识消费接口设计-2026-12-03.md>)（同级 `genesis-ai` 工作区）。

| Worker 调用方 | 通用接口 | Worker 接入要求 |
| --- | --- | --- |
| 本地 Agent | `/mcp/knowledge` 上的 `search_knowledge` | Worker 是 MCP 客户端，由宿主填入当前任务选定范围，校验结构化结果后按数据策略供模型使用。 |
| 知识选择器 | `GET /api/v1/knowledge/scopes` | 读取当前企业连接获准的知识库和文件夹，由本地任务保存选定的范围。 |
| 过滤条件选择器 | `GET /api/v1/knowledge/scopes/{scope_ref}/filter-vocabulary` | 列出选定范围内授权使用的标签和文档属性。客户端将条件按范围附在同一检索请求中。 |
| 引用卡片 | `GET /api/v1/knowledge/citations/{citation_ref}` | 点击时在线复核，展示对应修订的有限原文上下文与定位。 |
| 下载按钮 | `GET /api/v1/knowledge/documents/{document_ref}/content` | 使用服务端返回的文档引用，仅展示获准的动作。下载时重新校验，文件通过 Platform 返回。 |
| HTTP 检索客户端 | `POST /api/v1/knowledge/search` | HTTP 是通用消费入口。Worker 如需走 HTTP 完成首轮联调，可将其接到同一个本地检索工具，继续使用知识资源令牌和同一业务契约。 |

| 编号 | 改造项 | 验收要点 |
| --- | --- | --- |
| K-1 | 接入通用知识消费服务 | Worker MCP 调用通过本地宿主完成，Platform 执行召回前授权与出站过滤。HTTP 和 MCP 对相同主体、范围和授权返回一致的证据与业务错误。 |
| K-2 | 发现范围及过滤条件 | 按当前用户、组织和范围发现获准的文件夹、标签和文档属性。用户固定的条件由 Worker 宿主执行，Agent 只能进一步收窄。切换组织后重新发现，旧的范围和条件不能跨组织复用。 |
| K-3 | 固定来源证据与使用策略 | 仅下发当前调用方获准的证据、定位和用途限制。Worker 在入模前读取结构化结果，保留证据 ID 与引用的对应关系。 |
| K-4 | 引用与下载分别鉴权 | 过期、撤权或改为仅限受管环境的资料无法通过旧引用继续读取。仅检索资料可返回获准证据，预览和完整下载分别按当前权限开启。 |
| K-5 | 限额、超时与脱敏审计 | 两种入口执行同一服务端预算和审计策略。Worker 宿主的日志和工具轨迹不能绕过资料限制。 |

**本地资料与出站验收**。Worker 发出查询前按实际目的地检查查询中携带的本机内容。收到企业资料后，在模型上下文、历史、检查点、轨迹、自动记忆和二次出站入口执行用途限制。续聊或切换模型时按新上下文重新检索与评估，覆盖 BYOK。无法验证本机执行路径的资料先阻止进入本地任务，首轮按明确允许的样例验收。

**后续知识来源**。Worker 可将 Platform、本地混合检索、LLM Wiki、ima 和乐享接到同一任务的来源选择和引用展示。范围和引用归所属连接，由相应适配器解析。提供原始片段的来源可复用检索结构，生成式问答和专有操作按各自契约接入。

---

## 5. 模块四：Skill 与套件跨端分级及分发（二期核心）

**涉及位置**：`genesis-ai-platform/api/v1/skills.py`、`services/skill_service.py`、套件交付服务及 Studio 技能发布前端

### 5.1 数据模型与元数据扩展

1. **新增「适用端」字段 `target_runtimes`（多选数组）**：
   - 发布时记录初始适用端。已发布版本的适用端可由获权管理者直接调整，治理设置独立保存、记录审计并即时生效，发布内容快照和哈希保持不变。分发清单读取当前治理设置。`SKILL.md` 采用 [Agent Skills 规范](https://agentskills.io/specification) 的字符串 `compatibility`，用于描述环境要求。
   - `genesis_platform` 表示 Platform / Assistant 云端运行。
   - `genesis_worker` 表示兼容 Worker。进入目录或下载仍需单独校验组织及资源分发授权。
   - `portable_standard` 表示符合第三方通用格式。外部导出另行校验租户导出策略、内容可见性和发放权限。
   - **存量兜底迁移**：历史已有或未显式声明 `target_runtimes` 的 Skill，默认值为 `["genesis_platform"]`，绝不自动向 Worker 目录暴露。
2. **新增可移植运行依赖元数据 `runtime_requirements`**：
   - 作为版本内容随发布快照冻结。历史版本缺少声明时返回空值，后续发布时由作者补充。
   - `content_kind`：`prompt_template`（纯说明与模板） | `with_scripts`（含可执行脚本）；
   - `script_runtimes`：如 `["python>=3.11"]`；
   - `supported_os`：如 `["windows", "macos", "linux"]`；
   - `required_mcp_tools` 声明稳定的连接器 ID 和工具名，供 Worker 安装前预检。启用连接器和调用工具仍独立校验授权。
3. **版本可用性与更新提示**。沿用现有 `active`、`deprecated`、`revoked` 治理状态。新版本发布产生更新提示，强制撤回修改可用状态，已发布包与发布清单保持不可变。

### 5.2 Studio 发布界面调整

- 在技能编辑/发布页新增**「适用端」多选控件**（默认仅勾选「Platform 云端」），并在选项下方提供简明说明。
- 在版本记录提供「修改适用端」入口，使用版本治理修订号检测并发修改。增加跨端适用端前检查该版本的固定包，第三方通用需确认外发内容。
- 当发布者勾选「Worker 桌面端」或「第三方通用」时：
  - 首批仅开放纯说明与模板包。含脚本技能留在云端，待桌面执行隔离及各操作系统运行环境接入后再开放；
  - 若该技能依赖特定企业 MCP 工具，允许在表单中绑定 `required_mcp_tools`；
  - 勾选「第三方通用」时说明外发所需权限和脱敏要求。导出时服务端执行实际授权。

第三方通用导出使用独立的固定版本入口，校验当前适用端、技能与版本状态、内容可见性和租户导出策略。导出包以技能名为根目录，生成符合 Agent Skills 规范的 `SKILL.md`，保留正文和资源文件。Studio 的既有 ZIP 下载提供草稿或历史版本的原包。

### 5.3 发布前静态体检（Preflight Check）

当发布版本勾选了 `genesis_worker` 或 `portable_standard` 时，后端发布校验服务自动执行以下静态扫描，未通过时阻断发布或给出明确修复指引：

| 检查项 | 扫描规则 | 处理动作 |
| --- | --- | --- |
| **Platform 私有内置工具检查** | 扫描 `SKILL.md` 及清单中是否引用了 Platform 私有内置工具黑名单（如 `publish_xxx`、云端内部沙箱/工作流专用工具等）。 | **阻断**勾选 `genesis_worker` / `portable_standard`，提示作者改为仅 `genesis_platform`，或将该动作替换为企业标准 MCP 工具并在 `required_mcp_tools` 中声明。 |
| **云端绝对路径检查** | 扫描 `SKILL.md` 及 `scripts/` 中写死的云端容器绝对路径（如 `/app/`、`/data/`、`/mnt/`、`/opt/platform/` 等）。 | **告警/阻断**，要求改为相对技能根目录的路径（如 `scripts/run.py`、`assets/tpl.docx`）并通过命令行参数传入输入/输出目录。 |
| **包规范与安全边界检查** | 校验 Agent Skills 单根结构，拒绝符号链接、路径穿越和规范化路径冲突，限制解包文件数与总大小。纯说明模板包按允许的内容类型校验，拒绝脚本、可执行文件、含宏模板及其他可执行内容，允许经检查的普通模板文件。 | **阻断**发布，返回具体违规文件列表。 |
| **第三方导出脱敏检查** | 勾选 `portable_standard` 时，检查不能包含 Genesis 私有环境变量或内网固定地址，并校验外发确认标记。 | 未满足时**阻断** `portable_standard` 勾选。 |

### 5.4 面向 Worker 的目录发现、下载与在线复核接口

| 编号 | 接口 / 能力 | 具体要求 |
| --- | --- | --- |
| S-1 | 组织可发现能力目录 API | 按授权组织、主体权限、资源分发授权、版本可用性和 `genesis_worker` 兼容标记过滤，返回资源 ID、来源、最新可安装版本和运行依赖。以固定版本 ID 和包摘要标识具体资产。 |
| S-2 | 固定版本 Skill 包下载 API | 复用现有版本包存储、ZIP 校验和导出策略能力。下载时复核分发授权、目标端、版本可用性及受管资产约束。可信分发清单绑定来源、组织、资源 ID、版本 ID 和实际 ZIP 字节的 SHA-256，Worker 安装前验证。 |
| S-3 | 轻量在线授权复核 API | 新任务使用企业 Skill 前，按 `(resource_id, version_id, checksum_sha256)` 单次或批量复核。分别返回当前是否可用、拒绝原因及可选的最新可安装版本。失去组织授权、版本撤回、摘要不符或无法在线确认时，Worker 禁止新任务使用该资产。普通更新继续使用已受理任务固定的版本。强制撤回对运行中任务的处置在二期联调前明确。 |
| S-4 | 套件分发清单扩展 | 复用现有套件版本与发放机制，逐项校验 Skill 分发授权及 MCP 引用权限。清单包含可下载的固定版本包及已获权的托管连接器引用，附允许工具清单。手工配置的远程连接独立管理。企业共享密钥始终留在 Platform。 |

---

## 6. 模块五：MCP 代理网关、连接器分发与业务工具安全护栏

**涉及位置**：`genesis-ai-platform/api/v1/mcp.py`、凭据托管服务及对应业务服务层

### 6.1 直连配置复制与企业托管

**直连配置复制**。在 Studio 的 MCP 连接上提供「复制连接 JSON」。用户将 JSON 粘贴到 Worker 的「自定义 MCP → 添加 JSON 代码」，确认地址并按目标服务要求在本机单独授权。现有 Worker 导入页一次配置一个连接，Studio 按单个连接生成 `mcpServers` 片段。首版面向经确认允许直连的 Streamable HTTP 服务，JSON 仅含连接名、传输类型和可安全公开的目标地址。凭据、请求头、敏感 URL 参数、内网地址和 Studio 管理信息不进入剪贴板。依赖这些字段且无可直连端点的连接不提供复制入口。目标服务决定实际工具权限、用量与撤权。Studio 停用连接不会使已复制的本地连接失效。

```json
{
  "mcpServers": {
    "example_tools": {
      "type": "streamable-http",
      "url": "https://tools.example.com/mcp"
    }
  }
}
```

**企业托管网关**。内网访问、企业共享凭据、统一撤权或逐次审计有明确需求时，管理员将获准工具发布为 `gateway` 连接。Worker 获取 Platform 网关端点、允许工具清单和契约摘要。Platform 每次发现和调用复核 Genesis 身份、组织、连接器和工具权限，下游地址及凭据留在服务端。个人三方 OAuth 仅在用户、组织、连接器、下游资源及授权范围一致时复用。未绑定可返回 `needs_user_oauth` 和授权引导。停用或撤权后的新调用由网关拦截。

Worker 的本地 `stdio` 连接由本机管理。企业若要分发本地可执行程序，另行评估安装包来源、版本和沙箱约束。

### 6.2 业务写工具安全护栏与契约同步

| 编号 | 改造项 | 具体要求 |
| --- | --- | --- |
| M-1 | 动作标准化与白名单发布 | 将跨端高频业务动作（含原仅限云端 `publish_xxx` 中确需在 Worker 复用的发布/提交动作）封装为经管理员批准发布的远程 MCP Tool，统一挂在 `gateway` 模式下暴露。 |
| M-2 | 写操作幂等与回执查询 | 执行时校验动作级权限和适用审批。服务端在触发副作用前建立回执，将 `idempotency_key` 绑定到组织、主体、动作与规范化请求摘要，同键异参拒绝，并发同键收敛到同一回执。单独鉴权的回执查询区分执行中、成功、失败和结果未知。超时先查回执，只有下游提供去重保证时才按同键自动重试。 |
| M-3 | 连接器契约标识与同步 | 复用 `MCPServerConfigRevision` 与 `MCPCapabilityRevision` 作为配置和发现契约的权威。`contract_version` 是派生修订标识，`contract_sha256` 是规范化公开工具清单与 Schema 的摘要，供目录缓存复核。连接器启停及调用授权由网关按当前状态执行，模型可见工具名保持稳定。 |

---

## 7. 模块六：受管 Agent / Workflow 工具化发布（远期按需）

面向**不能下发为 Skill（涉及核心敏感 Prompt、私有数据或强合规逻辑）**、但员工在 Worker 处理本地文件时确需单次调用其结论的 Platform 智能体或 Workflow：

1. **发布开关**：在 Studio 的 Agent / Workflow 发布配置中增加「对外发布为远程 MCP Tool」选项，要求声明清晰的输入/输出 Schema 与最大执行超时。
2. **单次工具执行封装**。Platform 在 `gateway` 内桥接现有 Run 准入与执行，返回结构化结论或获权产物引用。创建、状态查询、取消和产物获取分别校验主体权限，长耗时操作通过工具回执关联内部 Run。Worker 只需消费工具契约与回执。

---

## 8. 核心接口最小数据结构参考（供 `genesis-ai` 建模联调）

### 8.1 Worker 组织模型目录项（`L-1` 扩展元数据示例）

```json
{
  "id": "genesis/qwen3-max-enterprise",
  "display_name": "通义千问 3 Max（企业版）",
  "org_id": "org_001",
  "is_default": true,
  "capabilities": {
    "tool_calling": true,
    "vision": true,
    "context_window": 128000
  },
  "compliance_tier": "enterprise_approved",
  "status": "enabled"
}
```

标准 `/v1/models` 保持兼容列表结构，上例用于展示组织目录所需的元数据。推理请求的 `model` 使用同一 `id`。请求携带面向模型网关的访问令牌，`X-Genesis-Org-Id` 若启用仅用于选择组织，计量渠道取服务端已验证的身份。

### 8.2 组织 Skill 目录项（`S-1` 返回示例）

```json
{
  "resource_id": "skill_bid_proposal_review",
  "name": "政企标书合规自检",
  "org_id": "org_001",
  "version_id": "c23793ff-8a65-4d1f-ac6c-ab4bcc1fb253",
  "version_label": "1.2.0",
  "checksum_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "target_runtimes": ["genesis_platform", "genesis_worker"],
  "runtime_requirements": {
    "content_kind": "prompt_template",
    "script_runtimes": [],
    "supported_os": ["windows", "macos", "linux"],
    "required_mcp_tools": ["conn_enterprise_kb:search_knowledge"]
  },
  "availability_status": "active",
  "updated_at": "2026-11-30T08:00:00Z"
}
```

### 8.3 托管 MCP 连接器描述符（供目录与套件引用）

```json
{
  "connector_id": "conn_feishu_docs",
  "name": "企业飞书文档",
  "org_id": "org_001",
  "access_mode": "gateway",
  "endpoint": "https://platform.example.com/mcp-gateway/conn_feishu_docs",
  "auth_mode": "platform_user_oauth",
  "user_binding_status": "bound",
  "oauth_bind_url": null,
  "contract_version": "cfg-7.tools-12",
  "contract_sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "allowed_tools": ["search_docs", "read_doc_summary"],
  "status": "enabled"
}
```

> 注：`auth_mode` 可取 `genesis_token`（原生能力/企业共享凭据，零配置直通）、`platform_user_oauth`（经 Platform 网关复用个人三方 OAuth，未绑定时 `user_binding_status = "unbound"` 并返回 `oauth_bind_url`）。手工直连的 JSON 示例见第 6.1 节。

### 8.4 通用检索请求与证据返回

采用 [Platform 知识消费接口设计](<../../../../genesis-ai/doc/design/Platform 知识消费接口设计-2026-12-03.md>) 第 2 节的范围、检索、证据与原文结构。检索请求的 `scopes[]` 为每个范围单独绑定子目录选项及标签或属性过滤。Worker 展示使用 `citation.ref` 打开引文，在下载按钮后使用 `actions.download.document_ref` 读取绑定版本的文件。模型引用在本次结果内使用 `evidence_id`。用途限制由 `usage_policy` 提供，Worker 按获准模型目的地、留存和二次出站规则执行。

---

## 9. 建议排期与跨仓联调顺序

为与 Worker 端实现节奏对齐，建议 `genesis-ai` 侧按三个阶段推进：

1. **一期交付身份、企业模型和只读知识检索。** 按 A-1～A-4、L-1～L-4、K-1～K-5 推进，先用一个企业模型和一个只读知识库验证端到端链路。Worker 优先通过 MCP 检索，同时使用 HTTP 获取范围和引用。独立 HTTP 客户端验证同一知识消费契约与资源授权。

   - **直连配置**。验证 Studio 单连接 JSON 可被 Worker 现有入口导入，复制内容仅含允许公开的地址和连接信息，授权由目标服务执行。

   - **身份与撤权**。验证登录、错误资源令牌、跨组织拒绝、撤权后的首个新请求和进行中流的终态。若确认一期支持组织切换，加入切换后的目录和凭据隔离验收。
   - **模型与账目**。验证无上游密钥下发、Tool Calling、硬额度并发预占、断连和缺失用量对账。
   - **检索与出站**。用同库不同权限及策略的文档验证召回、引用、预览、下载和日志。用获权样例验证 BYOK 切换、续聊及本机留存路径。

2. **二期交付纯说明与模板 Skill。** 完成第 5 节的存量兜底、发布校验、目录、下载及在线复核。验证包篡改被拒绝、重复安装收敛、旧任务固定版本，以及离线或强制撤回后新任务无法使用企业资产。
3. **三期扩展连接器和受管工具。**
   - 补齐 **模块五** 的企业共享凭据代理转发、个人三方 OAuth 两端复用（`needs_user_oauth` 引导闭环）、业务写工具幂等回执与连接器契约变更同步；
   - 按真实需求推进含脚本技能、本地 `stdio` 程序分发评估及 **模块六（Agent-as-a-Tool MCP 发布）**。

### 开工前待确认

- **多组织归属**。确认单账号多组织切换是否纳入一期，以及 Platform 成员关系与 `org_id` 到 `tenant_id` 的权威映射。该决定明确前，可使用已验证的归属租户完成首期联调。
- **撤权与在途调用**。确认登出、成员移除、资源停用分别如何处理已受理 SSE 和运行中的本地受管 Skill，并给出验收可测的生效时限。
- **远程 Run 的长期定位**。Platform 仓库协作规范仍将桌面端直接提交远程 Agent Run 列为目标。确认它是延期，还是由受管 Agent / Workflow 工具化承接，并同步两仓的长期约定。
