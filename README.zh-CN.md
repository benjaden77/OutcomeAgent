# OutcomeAgent

[English](README.md) · **简体中文** · [繁體中文](README.zh-TW.md)

**告诉 Codex 你想达到什么结果，以及怎样才算验收通过。** 在 Mac 上，OutcomeAgent v3 用一个本地 Codex 主对话协调开发。规划角色拆分任务，开发角色隔离改动，另外的角色独立复测并审查证据。

例如，CSV 导出的单元测试全部通过，用户下载的文件却只包含第一页。让验证者重新打开文件，逐一对照筛选结果中的所有 ID。只要漏掉一条，开发者就有了可以复现和修正的问题。

| 组件 | 提供的功能 | 使用范围 |
| --- | --- | --- |
| [OutcomeAgent v3](outcome/guide.md) | 六个研发角色、任务队列、Git 工作树和 PR 检查 | 每个 Codex 主目录安装一次 |
| [QuantRoles 1.0](QuantRoles/README.md) | 六个量化研究角色，八个台股与美股研究工具 | 按项目选装 |
| [QuantLab v14](QuantLab/README.md) | 离线查阅 184 个候选特征、66 个标签和 37 张模型或方法卡 | 直接在仓库中打开 |

本指南的三种语言版本覆盖相同的操作。角色指令、安装提示、技术手册和研究方法库主要使用简体中文。你可以指定 Codex 的回复语言。

## 1. 在 Mac 上安装

使用支持自定义子 Agent 的本地 Codex 和系统自带的 Bash。请将本仓库放在业务项目之外。基础安装不依赖 Python，任务队列与 PR 状态查询需要 Python 3.9+。使用工作树时建议安装 Git 2.28+，目标仓库应已有初始提交。

```bash
mkdir -p "$HOME/Developer"
git clone https://github.com/benjaden77/OutcomeAgent.git "$HOME/Developer/OutcomeAgent"
cd "$HOME/Developer/OutcomeAgent"
less install.sh
```

按 **q** 退出预览。安装前请阅读[全局规则](rules.md)。如果你已克隆本仓库，进入原目录即可，跳过克隆步骤。

```bash
/bin/bash install.sh --install && /bin/bash install.sh --check
```

安装器优先使用 `CODEX_HOME`，默认目录为 `~/.codex`。它会将六份角色配置放进 `agents/`，将配套工具放进 `outcome/`，在 `AGENTS.md` 及已经存在且非空的 `AGENTS.override.md` 中维护带标记的规则段。变更会备份到 `outcome-backup.*`。安装不修改 `config.toml`，无需管理员权限或 GitHub 登录。

## 2. 验证角色是否生效

在**自己的项目中新建本地对话**，把以下内容发给 Codex。

```text
OutcomeAgent v3，只读演练。请分别委派 integration_planner 和 outcome_reviewer。
阅读器在第 37 页提示笔记保存成功，重启后却回到第 1 页，笔记也消失了。
单元测试全部通过。你们各自会检查哪些证据？能否验收？
请报告实际调用的角色。禁止改文件、联网、创建队列或工作树。
```

在活动记录里查看两个角色是否都被实际调用。合格的审查应分开核对页码恢复和笔记持久化，并判定当前结果未通过。`--check` 只能确认安装文件匹配。若看不到委派记录，请核对 Codex 主目录、项目覆盖规则和客户端的子 Agent 支持情况。

日常在对话中直接说 **OutcomeAgent v3**。安装器不会注册 `$outcome-agent` 快捷方式、开启定时任务或连接两个独立对话。

**两个本地对话独立验收** · [配置方案 B](handoff/README.zh-CN.md)，让 Codex 开发端提交原始证据，ChatGPT Work 主审先独立判断，再将返工要求交还开发端。

## 3. 运行一次有预算的开发任务

```text
OutcomeAgent v3，请修复当前项目的 CSV 导出。导出应包含筛选条件下的所有分页，
并排除其他用户的记录。先复现问题，在本地独立工作树里修复。
让另一名 Agent 重新打开 CSV，核对完整 ID、数量、金额合计，并测试空结果。
对同一个提交进行审查。总共最多尝试 6 次，同时最多 2 项。
不推送。交付时报告提交版本、验证证据和剩余风险。
```

| 角色 | 职责 |
| --- | --- |
| `integration_planner` | 明确依赖、每个人可修改的范围和整合顺序 |
| `outcome_researcher` | 调查证据，提出可以验证的小型实验 |
| `outcome_builder` | 复现问题、实现功能并自测 |
| `outcome_verifier` | 独立复测用户操作路径、反例与回归问题 |
| `outcome_reviewer` | 对照最初的验收标准，审查同一版本的结果 |
| `outcome_github` | 只读检查 PR、持续集成和评审状态 |

主对话负责任务队列与整合。要并行处理独立改动，可用 **Swarm**。想用同一基线比较多个方案，可用 **Arena**。保持正确性要求不变、逐轮改进同一指标，可用 **Hillclimb**。每个计划默认最多尝试六次，同时最多处理两项。候选方案和重试都占用预算。

**恢复任务**时，说明计划编号，让 Codex 先核对队列、当前版本、在途任务负责人和剩余额度。每个计划只保留一个协调者。

**交付到 GitHub** 可单独授权。远端工作流需要推送权限和已登录的 GitHub CLI（`gh`）。请给主对话指定仓库和目标分支，明确允许它推送通过验收的整合分支并创建或更新草稿 PR。要求它核对最新提交的 CI。合并与部署需要另行授权。详见 [Git 协作手册](outcome/workflow.md)。

## 4. 使用可选的量化研究工具

### QuantRoles · 为单个项目安装

请进入**另一个量化项目的根目录**，确认其中有 `.git` 或 `AGENTS.md`。使用 Python 3.9+ 和系统 IANA 时区数据。若工具仓库的路径不同，请修改第一行。

```bash
OA="$HOME/Developer/OutcomeAgent"
python3 -I -B "$OA/QuantRoles/install.py" --install
python3 -I -B "$OA/QuantRoles/install.py" --check
```

安装器会写入项目指令、`.codex/agents/quant_*.toml` 和 `.outcome-quant/`。提交前先检查本地改动。在这个量化项目中新建本地对话，尝试以下只读任务。

```text
OutcomeAgent v3，请委派 quant_data 和 quant_risk 盘点现有数据。
把中短线选股和高频执行分开评估，说明仅凭五档报价能对撤单作出哪些判断。
不下载数据、不写文件、不训练、不回测、不下单。
```

### QuantLab · 离线查询

回到工具仓库，打开本地 HTML，或用 Python 3.10+ 标准库查询。

```bash
cd "$HOME/Developer/OutcomeAgent"
open QuantLab/methods.html
python3 -I -B QuantLab/plan.py route HF01
python3 -I -B QuantLab/plan.py route MF04
python3 -I -B QuantLab/plan.py pipeline QF10
```

`HF01` 和 `MF04` 分别展示高频和中频研究方案。`QF10` 说明如何排查订单已受理却没有成交的问题。这些命令只读取本地定义。目录中的数量代表候选研究方法，无法据此判断模型是否经过训练或策略能否盈利。

**用合成样本核对行情延迟。** 无需安装两个扩展，在本仓库根目录执行以下命令。

```bash
python3 -I -B QuantRoles/tools/opening.py QuantRoles/examples/opening_demo.jsonl --as-of 2025-05-06T09:00:00+08:00
python3 -I -B QuantRoles/tools/opening.py QuantRoles/examples/opening_demo.jsonl --as-of 2025-05-06T09:00:00.030+08:00
```

第一条应显示实际开盘未知。30 毫秒后，第二条应显示开盘价 100、成交 4,000 股。这个例子验证程序在何时能看到成交记录。请将真实行情、凭据和私人实验日志保存在本仓库之外。套件不会发送实盘订单。

## 5. 测试、更新与移除

在本仓库根目录运行以下离线检查。核心 Git 测试使用临时本地仓库和模拟的 GitHub CLI。最后两条仅检查 QuantLab 的文档与规划。

```bash
python3 -I -B -m unittest discover -s tests
python3 -I -B -m unittest discover -s QuantRoles/tests
python3 -I -B -m unittest discover -s QuantLab/tests -p 'test_*_docs.py'
python3 -I -B -m unittest discover -s QuantLab/tests -p 'test_*_plan.py'
```

- **更新**时在工具仓库运行 `git pull --ff-only`，检查差异，重新执行全局安装和检查。QuantRoles 需要按项目单独检查，更新验证完成前请保留原安装器。QuantLab 直接读取仓库中的文件。
- **遇到冲突**时安装会停止。先备份本地修改，再比较提示中的文件和随包版本。确认运行检查的环境与 Codex 一致。
- **移除 QuantRoles** 时，在目标项目根目录运行 `python3 -I -B "$HOME/Developer/OutcomeAgent/QuantRoles/install.py" --remove`。
- **移除全局团队**时，在工具仓库运行 `/bin/bash install.sh --remove`。安装器仅移除匹配的受管文件与规则段，保留项目历史、工作树和备份。

## 进阶资料

[使用场景](outcome/examples.md) · [验收反例](cases.md) · [协作方式](outcome/playbooks.md) · [详细手册](GUIDE.zh-CN.md) · [配置与维护](CodexGlobal.md) · [量化研究流程](QuantLab/PIPELINE.md)

工作流设计参考了 Lauren Tan 的 [pstack](https://github.com/cursor/plugins/blob/main/pstack/README.md)。使用 OutcomeAgent 无需安装 pstack 或 Cursor。
