# Genesis Worker OpenJiuwen Git 协作与官方同步指南

本文档定义 `genesis-worker-openjiuwen`（基于 `openJiuwen-ai/jiuwenswarm` Fork 的独立衍生项目）的长期分支管理规范与日常 Git 操作手册，确保产品独立迭代与官方上游同步、向官方贡献 PR 之间互不干扰。

---

## 一、远程仓库定位

| 远程别名 | 仓库地址 | 角色与权限 |
|---|---|---|
| `origin` | `https://github.com/capemeta/genesis-worker-openjiuwen.git` | **自己的 GitHub 仓库**：日常开发分支、产品主线、以及贡献分支 `contrib/*` 均推送至此 |
| `upstream` | `https://github.com/openJiuwen-ai/jiuwenswarm.git` | **官方上游仓库**：仅用于 `fetch` / `merge` 获取官方更新，严禁直接推送 |

---

## 二、分支结构与管理规范

```text
官方仓库 upstream
└── develop
    ├──▶ 自己的产品主线 origin/develop
    │    ├── feature/xxx      # 产品新功能、业务扩展、架构调整
    │    ├── fix/xxx          # 产品日常 Bug 修复
    │    ├── hotfix/xxx       # 生产环境紧急修复
    │    └── release/x.x.x    # 版本发布与稳定维护
    │
    └──▶ 官方贡献分支 origin/contrib/xxx
         └── GitHub PR ──▶ openJiuwen-ai/jiuwenswarm:develop
```

### 分支职责总表

| 分支类型 | 创建来源（起点） | 主要用途 | 推送目标 | 最终合并目标 |
|---|---|---|---|---|
| `develop` | 已有主线 | 自己的长期产品开发主线（保留官方功能 + 定制功能 + 吸收官方更新） | `origin/develop` | 长期保留 |
| `feature/xxx` | `develop`（最新 `origin/develop`） | 自己产品的新功能、业务扩展、架构调整 | `origin/feature/xxx` | `develop`（完成后可删除） |
| `fix/xxx` | `develop`（最新 `origin/develop`） | 自己产品的日常 Bug 修复 | `origin/fix/xxx` | `develop`（完成后可删除） |
| `hotfix/xxx` | 对应 `release/x.x.x` 或线上基线 | 生产环境紧急修复 | `origin/hotfix/xxx` | 对应维护分支及 `develop` |
| `release/x.x.x` | `develop` | 版本发布、发布前测试与稳定版本维护 | `origin/release/x.x.x` | 稳定后打 Tag 并回并 `develop` |
| `contrib/xxx` | `upstream/develop`（**严禁从自己 `develop` 创建**） | 向官方贡献的通用 Bug 修复或通用功能 | `origin/contrib/xxx` | GitHub PR → `openJiuwen-ai/jiuwenswarm:develop` |

### 核心隔离原则

1. `origin/develop` 是自己的下游开发主线，不等同于官方 `upstream/develop`。
2. `feature/*`、`fix/*` 从自己的 `develop` 创建；`contrib/*` 必须直接从干净的 `upstream/develop` 创建。
3. 严禁把包含业务定制代码的 `develop` 直接向官方发起 PR；若需贡献 `develop` 中已有的通用修改，必须新建 `contrib/*` 后通过 `cherry-pick` 挑选干净提交。
4. 按需创建各类分支，不预先创建空分支。

---

## 三、日常 Git 操作手册

### 1. 查看当前分支

```bash
git branch
# 或查看当前分支与精简工作区状态
git status -sb
```

### 2. 查看远程仓库

```bash
git remote -v
```

确认输出中 `origin` 指向 `capemeta/genesis-worker-openjiuwen.git`，`upstream` 指向 `openJiuwen-ai/jiuwenswarm.git`。

### 3. 查看分支跟踪关系

```bash
git branch -vv
```

本地 `develop` 应显示跟踪 `[origin/develop]`。

---

### 4. 自己项目的新功能开发（`feature/xxx`）

```bash
# 1. 切回自己的 develop 并同步远程最新状态
git switch develop
git pull origin develop

# 2. 创建功能分支
git switch -c feature/knowledge-base

# 3. 开发并提交（遵循 Conventional Commits）
git add <修改的文件>
git commit -m "feat(scope): add knowledge base support"

# 4. 推送到自己的 GitHub（可选，便于备份或协作）
git push -u origin feature/knowledge-base

# 5. 功能完成且测试通过后，合回自己的 develop
git switch develop
git pull origin develop
git merge --no-ff feature/knowledge-base
git push origin develop

# 6. 清理已合并的临时分支
git branch -d feature/knowledge-base
git push origin --delete feature/knowledge-base
```

---

### 5. 自己项目的 Bug 修复（`fix/xxx`）

```bash
# 1. 基于最新 develop 创建修复分支
git switch develop
git pull origin develop
git switch -c fix/agent-execution

# 2. 修复并验证测试后提交
git add <修改的文件>
git commit -m "fix(agent): resolve execution issue"

# 3. 合回自己的 develop 并推送
git switch develop
git merge --no-ff fix/agent-execution
git push origin develop

# 4. 删除临时分支
git branch -d fix/agent-execution
```

---

### 6. 发布与紧急修复（`release/x.x.x` / `hotfix/xxx`）

**创建发布分支：**

```bash
git switch develop
git pull origin develop
git switch -c release/1.0.0
git push -u origin release/1.0.0
```

**生产环境紧急修复：**

```bash
# 1. 从对应 release 分支拉出 hotfix
git switch release/1.0.0
git switch -c hotfix/production-crash

# 2. 修复并提交后，合并回 release 分支与 develop
git switch release/1.0.0
git merge --no-ff hotfix/production-crash
git push origin release/1.0.0

git switch develop
git merge --no-ff hotfix/production-crash
git push origin develop

# 3. 清理临时 hotfix 分支
git branch -d hotfix/production-crash
```

---

### 7. 向官方贡献代码（`contrib/xxx`）

#### 场景 A：从零开始为官方修 Bug / 提新功能

```bash
# 1. 获取官方最新提交
git fetch upstream

# 2. 基于官方 upstream/develop 创建干净的贡献分支
git switch -c contrib/fix-agent-bug upstream/develop

# 3. 修改代码并验证测试后提交
git add <修改的文件>
git commit -m "fix(agent): resolve execution issue"

# 4. 推送到自己的 origin（不要推送到 upstream）
git push -u origin contrib/fix-agent-bug
```

然后在 GitHub 创建 Pull Request：

- **Base repository**：`openJiuwen-ai/jiuwenswarm` / **Base branch**：`develop`
- **Head repository**：`capemeta/genesis-worker-openjiuwen` / **Compare branch**：`contrib/fix-agent-bug`

#### 场景 B：自己的 `develop` 中已有通用提交，单独抽离贡献给官方

```bash
# 1. 基于官方最新 upstream/develop 创建干净分支
git fetch upstream
git switch -c contrib/improve-memory upstream/develop

# 2. 挑选需要贡献的提交（可先用 git log --oneline develop 查找 commit hash）
git cherry-pick <commit-hash>

# 3. 核对改动中不含任何私人业务定制代码
git diff upstream/develop --stat

# 4. 推送到 origin 并发起 PR
git push -u origin contrib/improve-memory
```

#### 官方合并 PR 后的同步

官方合入后，通过常规同步流程把改进吸收回自己的 `develop`：

```bash
git fetch upstream
git switch develop
git merge upstream/develop
git push origin develop
```

> 若官方尚未合并但急需在自己产品中使用，可从 `contrib/*` 仅 `cherry-pick` 对应提交到自己的 `develop`，不要把整个未合并的 `contrib/*` 分支直接合入。

---

### 8. 持续吸收官方 `upstream/develop` 更新

```bash
# 1. 获取官方最新代码
git fetch upstream

# 2. 切回自己的 develop 并确认工作区干净
git switch develop
git status -sb

# 3. （可选但推荐）若近期定制改动较多，合并前先建本地备份分支
git branch backup/develop-before-sync

# 4. 合并官方更新
git merge upstream/develop

# 5. 若发生冲突：先分析冲突原因，确保保留自己的定制逻辑，解决后执行相关测试再提交
# 6. 确认无误后推送到自己的 GitHub
git push origin develop
```

---

## 四、本仓库 Git LFS 特殊注意事项

上游镜像仓库中 `docs/assets/videos/*.mp4` 引用了 6 个 Git LFS 对象，但远程 LFS 服务端返回 `404`。在新机器重新克隆或切分支时若遇到 `smudge filter lfs failed` 报错，请通过环境变量临时跳过 LFS 下载：

```bash
# Git Bash 中克隆：
GIT_LFS_SKIP_SMUDGE=1 git clone https://github.com/capemeta/genesis-worker-openjiuwen.git

# 检出文件遇到 LFS 404 时：
GIT_LFS_SKIP_SMUDGE=1 git checkout -- <path>
```

PowerShell 中使用：

```powershell
$env:GIT_LFS_SKIP_SMUDGE="1"
git clone https://github.com/capemeta/genesis-worker-openjiuwen.git
Remove-Item Env:GIT_LFS_SKIP_SMUDGE
```

---

## 五、操作安全红线

- **禁止**在 `develop` 上使用 `git reset --hard` 强行覆盖本地或定制提交。
- **禁止**对公共主线 `develop` 随意使用 `git push --force` 或 `git push --force-with-lease`。
- **禁止**向 `upstream` 执行 `git push`。
- 合并官方更新遇到冲突时，必须先分析冲突并验证测试，再完成合并提交。
