# OutcomeAgent 3.0 · Mac 上的 Codex 全局团队

[English](README.md) · [简体中文快速上手](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

一次安装，每个本机项目都可以在一个主对话中调用。目标是让团队自己发现问题、提出方案、开发、独立验证和修复。开发过程可以改道，最终验收标准由你决定。面向普通应用、网页、API、命令行、数据和模型研究等项目。量化交易只是其中一个示例。

## 高频与中频全流程复核 · 2026-12-28

[查看 24 项修订与反例](QuantLab/PIPELINE.md#review)　[数据采集交接](QuantLab/PIPELINE.md#intake)　[待验证项](QuantLab/PIPELINE.md#residual)

在交互页打开「全流程复核」，或在 QuantLab 目录使用 python3 -I -B plan.py pipeline review。高频、中频、共用各 8 条。复核没有运行策略，没有修改采集、训练或交易程序。

## 端到端量化研究流程整合 · 2026-12-28

[交互目录](QuantLab/methods.html)　[完整手册](QuantLab/PIPELINE.md)　[高频与中频交接表](QuantLab/pipeline.csv)　[Mac 使用与维护](CodexGlobal.md)

QuantLab 第 14 版把原有 10 个方案接入高频和中频各 18 个阶段。每步列出所需输入、交接记录、验收、六个研究角色如何分工及失败后应重新核验的环节。先查 HF02 和 MF03，再查 QF10 了解零成交的处理。可在 QuantLab 目录用 python3 -I -B plan.py pipeline roles 或 python3 -I -B plan.py pipeline LM39 只读反查。没有执行策略或开启自动研发。

## 实盘监控与持续优化 · 2026-12-28

[离线交互](QuantLab/methods.html)　[公式与复核手册](QuantLab/MONITOR.md)　[36 张双频卡](QuantLab/monitor.csv)

按高频和中频查看绩效、零成交、因子失效、模型漂移、重训与经济退出。80 项方法含 10 个离线算例。用 python3 -I -B plan.py monitor YG02 查重训条件，YX10 查退出，或按原有 184 个特征、66 个标签及 37 个模型反查。只读查阅，不连接行情、账户或训练服务。

## 实盘交易与生产环境部署 · 2026-12-28

[离线交互](QuantLab/methods.html)　[部署设计与故障手册](QuantLab/PRODUCTION.md)　[36 张双频卡](QuantLab/production.csv)

高频和中频各 18 张卡，辅以 4 份券商接口对照、10 项资金及订单规则、10 项容错方法、10 项生产控制和 8 个交互算例。在 QuantLab 中用 python3 -I -B plan.py production ZX02 查超时待核，ZC05 查资金预占，ZK06 查主备隔离，ZG10 查退场与复位。本版只读方法文档，无交易连接、后台进程或上线动作。原模拟验证和稳健性模块保持独立。

## 模拟交易与实盘上线前验证 · 2026-12-28

[离线交互](QuantLab/methods.html)　[完整推导、故障演练与评审表](QuantLab/PAPER.md)　[36 张双频卡](QuantLab/paper.csv)

高频和中频各 18 项，另有 10 项共用规则、10 项漂移监测、10 项验收与 8 个交互算例。在 QuantLab 中用 python3 -I -B plan.py paper WX06 查回测与模拟差异，用 WK05 查迟到标签或 WG10 查评审条件。此入口只读文档，不连接行情、不启动模拟或发送委托，不赋予实盘权限。更新已安装项目时按需同步 QuantLab 及项目约定。

## 策略稳健性与统计显著性验证 · 2026-12-28

[离线交互](QuantLab/methods.html)　[公式、时间表与验收方法](QuantLab/ROBUST.md)　[38 张双频方法卡](QuantLab/robust.csv)

高频按订单簇、交易日和可执行情景验证。中频按共同日期、持仓和行业状态验证。另含 16 组统计方法、8 项共用设计、8 项独立验收和 8 个合成算例。可在 QuantLab 内用 `python3 -I -B plan.py robust RX01` 查滚动切分，用 RK14 查过拟合诊断或 RG08 查验收条件。只读入口不会运行策略、回测、重采样或模拟。现有全局安装按需同步 QuantLab 与项目约定。

## 回测系统与绩效归因 · 2026-12-28

[离线交互](QuantLab/methods.html)　[完整公式与报告模板](QuantLab/BACKTEST.md)　[38 张双频方法卡](QuantLab/backtest.csv)

高频按消息顺序核对队列、成交和库存，中频按持有期分析组合、基准和行业贡献。另附 8 项共用规则、16 组绩效指标、8 项零成交诊断及 8 个合成算例。在 QuantLab 内用 `python3 -I -B plan.py backtest BX01` 查询八组对照。替换为 BZ01 查零成交，BX03 查实施差额，BC07 查亏损复盘。只读查询不运行回测。已有全局安装可按需同步 QuantLab 与量化项目约定。

## 投资组合构建与风险管理 · 2026-12-28

[交互查看](QuantLab/methods.html)　[完整公式与算例](QuantLab/PORTFOLIO.md)　[38 张方法卡](QuantLab/portfolio.csv)

高频 18 张卡讲库存、在途额度和极端事件，中频 20 张卡讲资金分配、相关性、风险平价、Kelly 和动态降杠杆。两者共用 8 项账户规则、12 个极端情景与 8 个合成算例。可从原有决策、执行及场所规则反查。在 QuantLab 目录中用 `python3 -I -B plan.py portfolio PX02` 查看等风险算例，或替换为 PH04、PM10、PC05、PS12 等编号。仅查询定义与示例。已有全局安装可仅同步 QuantLab 和所需的量化项目约定。

## 交易执行与市场撮合模拟 · 2026-12-28

[交互查看](QuantLab/methods.html)　[公式与事件顺序](QuantLab/EXECUTION.md)　[35 张执行方法卡](QuantLab/execution.csv)

高频 18 张和中频 17 张方法卡与原有 29 张决策卡衔接。另含 8 项共用规范、12 项台美市场规则和 8 个分步算例。在 QuantLab 目录中执行 `python3 -I -B plan.py execution EH08` 可查看被动排队方法。也可改为 EM11、DH05、DM16、LH21、EV01 或 EX01。只查询定义，未接入实际订单、撮合引擎或策略。本机只需按需同步 QuantLab，无须重装全局团队。

## 预测到决策 · 2026-12-28

[交互查看](QuantLab/methods.html)　[公式与交接](QuantLab/DECISION.md)　[高频和中频决策卡](QuantLab/decision.csv)

13 张高频卡和 16 张中频卡分别说明何时保留不交易、如何估算仓位以及触发退出后怎样核对余量。按 66 个标签与 37 种模型或方法反查。点击「完整算例」阅读从预期收益到放弃交易的核算。另含 6 个交互算例、7 项共用规则和 9 项台美市场条件。

在 QuantLab 下执行 `python3 -I -B plan.py decision LH21`。编号可以换成 DM13、DH06、LM03、M03、K05、G03 或 X02。仅查方法，不执行交易、训练或回测。原全局团队无需重装，更新仓库后请核对本地副本。

## 模型训练与验证 · 2026-12-28

[打开训练搭配](QuantLab/methods.html)　[完整方法与切分](QuantLab/TRAINING.md)　[按目标](QuantLab/training.csv)　[按特征](QuantLab/feature_training.csv)　[按模型](QuantLab/model_training.csv)

在 QuantLab 目录用 `python3 -I -B plan.py training LH21` 查看首成的训练安排，或将编号换成 LM06、mf_beta_20、M03、HA 和 T5。此入口只读设计，未改变模型计算、全局配置或交易权限。完整的时间嵌套调参与独立验收仍待实现。已有项目同步 QuantLab 目录即可。

## 标签工程 · 2026-12-28

[查标签](QuantLab/methods.html)　[公式手册](QuantLab/LABELS.md)　[66 项定义](QuantLab/labels.csv)

高频 28 项与中频 38 项分开定义。已有项目只需同步 QuantLab。进入该目录后用 `python3 -I -B plan.py label LH21` 查看首成，用 `python3 -I -B plan.py label LM39` 查看公告后累计异常收益。仅为方法查询。原有生成接口仍限 LH01、LM01。没有改变全局安装器、角色或交易权限。

## 特征筛选与验证 · 2026-12-28

[查看方法](QuantLab/methods.html)　[验证手册](QuantLab/SCREENING.md)　[184 项清单](QuantLab/screening_map.csv)

已安装的用户只需更新 QuantLab 目录。进入该目录用 `python3 -I -B plan.py screen mf_return_1` 查单列验证设计，或用 `python3 -I -B plan.py screen FS05` 查模型贡献与整组替代。均为只读查询，没有对市场数据运行策略或产生排名。

## 量化方法查询 · 2026-12-28

[打开方法库](QuantLab/methods.html)　·　[完整数学手册](QuantLab/reference.md)　·　[字段与调用说明](QuantLab/README.md)

本次独立新增 QuantLab。已有全局团队和 QuantRoles 不用重装。要查看说明，在 QuantLab 目录执行 `python3 -I -B plan.py route MF04`。只查询方法，无行情读写。10 个方案、184 项候选特征、37 张方法卡，五张基线卡有程序接口。其余研究方法仅有方案定义。此目录不被全局或项目安装器写入，不自动注册角色。需要代码时只同步 QuantLab 目录。不要把完整字典复制进常驻指令。

## 已安装的项目如何更新

**2026-12-28 维护版**　核心仍为 3.0。只改分工和验收要求时，请打开 [CodexGlobal.md 的原地更新段落](CodexGlobal.md)，将「原地更新 · 已有量化项目」一节的指令发给 Mac 上目标项目里的 Codex。已有相同要求就跳过，保留其他项目及原有全局配置。无需重新执行安装。

[QuantRoles 项目扩展](QuantRoles/README.md) 随本包提供，仅在需要独立量化角色和配套工具的项目中单独启用。已有同版扩展可直接复用。全局安装脚本不会自动安装该扩展，也不会启动采集、实盘或后台任务。

## 第一次用，先安装再试跑

首次安装或需要升级程序时，将安装包解压到项目外。确认打开的是含 install.sh 的 OutcomeAgent 目录。

**方式一，交给 Mac 本机 Codex。** 在 Codex 选择本机，打开包含 install.sh 的文件夹，直接发送下面一段。

> 在这台 Mac 上全局安装或升级 OutcomeAgent v3。请先读 README.md、install.sh、rules.md、agents 和 outcome 下的文件。确认本机实际 CODEX_HOME，核对原有配置和同名文件。运行 /bin/bash install.sh --install，然后运行 /bin/bash install.sh --check。保留旧有团队和项目设置，报告六个角色、脚本、依赖检查及备份位置。不要修改权限、登录 GitHub 或执行任何项目任务。若写入受限，告诉我应在哪个目录运行安装命令。

**方式二，使用终端。** 在 Finder 中进入新解压的 OutcomeAgent 目录，右键该文件夹，在此文件夹打开终端。也可以先在终端输入 `cd `，再拖入文件夹并回车。执行一次以下命令。

```bash
/bin/bash install.sh --install && /bin/bash install.sh --check
```

脚本只写入本机 Codex 主目录，默认 `~/.codex`，自定义环境优先使用 `CODEX_HOME`。若终端和桌面 App 指向不同目录，请在正确的环境安装。若下载目录提示 Operation not permitted，请将解压目录移到自己可读的开发目录。无需 sudo，无需 TeamStudio 或另设服务器。

**在任一本机项目新建一次对话**，让 Codex 重新读取指令。先做这个不写文件的检查。

```text
OutcomeAgent v3，只读演练。请实际委派 integration_planner 和 outcome_reviewer。
阅读器通过所有单测，第 37 页显示笔记保存成功，重启后回到第 1 页且笔记丢失。
分别判断应检查的证据、首个可验证的原因和验收结论。
说明实际使用了哪些子 Agent。禁止联网、创建文件、工作树和队列。
```

预期能在本机 Codex 的活动中看到两个子任务。回复应分别核对页码与笔记持久化，不能仅凭成功提示验收。若未显示真实子任务，先核对是否选了本机、是否新开对话、--check 结果、是否使用相同 CODEX_HOME，以及项目覆盖指令和指令长度。配置文件安装成功不等于客户端已经加载。安装后每项任务可留在一个主对话中。

## 下一次直接描述目标

```text
OutcomeAgent v3，按结果迭代。修复当前项目的导出功能。用户应拿到所有
符合筛选条件的记录，不能漏掉下一页，也不能看到其他用户的数据。
先复现，在独立工作树完成修复。请让未参与开发的 Agent 重新打开导出文件，
核对完整 ID、数量和金额。失败就定位并修复再验证。最多 6 次尝试，
同时最多 2 项。只在本地开发，不推送。交付时给我版本、证据和剩余问题。
```

日常用中文说“团队模式”“按结果迭代”“按结果开发”或点名 OutcomeAgent 即可。只咨询、只规划的指令保持只读。未点名的普通单次请求不强制启动整套工作流。这些是自然语言约定，不注册新的斜杠命令。支持长任务的客户端可配合 `/goal`，目标中写明验收证据、停止条件和预算。

| 你需要什么 | 可以直接补充的要求 |
|---|---|
| 调查问题 | 让研究员合并重复线索，先找到最小反例。需要外部资料时查官方来源并列出适用条件 |
| 并行开发 | 用 Swarm 独立实现前端和后端，共享接口先确定，按依赖整合 |
| 多方案对比 | 用 Arena 从同一基线试两个方案，统一测量和验收，允许全部淘汰 |
| 指标优化 | 用 Hillclimb 逐轮对照，改善性能同时保持正确性，两轮停滞换思路 |
| 继续旧计划 | 恢复本项目的指定计划，先查队列、版本、旧负责人和剩余预算。确认安全后继续，禁止重复提交 |
| 旧版已停止 | 查原 RUN 和历史证据，保留旧结论。我明确授权新阶段最多 4 次尝试，只做本地开发 |
| 跟踪多个 PR | 只读检查已登记的 PR 及最新 SHA 的 CI、冲突和评审。按原授权修复，禁止合并 |

另有 [八段完整场景](outcome/examples.md)、[辨别假成功的案例](cases.md)、[主会话操作手册](outcome/guide.md)、[多 Agent 分工](outcome/playbooks.md) 和 [Git 工作树及 GitHub 操作](outcome/workflow.md)。

## v3 增加了什么

- 主对话负责目标、排序、调度、整合和授权。六个自定义角色按需调用，同一开发角色可承担多个独立任务。并发能力受客户端和资源限制。
- 外循环从项目内的日志、用户反馈、测试结果及允许访问的资料中找新问题。内循环实际开发、复测和修正。失败经验按项目留存，适合自动检查的共性问题优先转为回归测试。
- 计划队列支持按优先级和依赖领取、共享资源互斥、预算、候选比较、暂停、接手、版本失效和经验记录。默认每个计划共 6 次尝试、同时最多 2 项，可在开始前明确修改。单项可包含多个协作模块。每个候选及重试都计入总预算。
- 保留原来的分支和有序整合方式。独立任务可分别交付，默认每项一个整合分支和一张草稿 PR。可以按次或在有限时间内查询多张 PR。主会话在当前任务中处理失败、修复和重新验证。
- 失败的研究可以保留在本地，单独授权后可以归档至指定私有仓库。归档不会让失败结果变成已达标。

| 角色 | 职责 |
|---|---|
| integration_planner | 检查当前项目、依赖、工作树和整合顺序 |
| outcome_researcher | 分析证据、主动调研、推荐新方向和淘汰条件 |
| outcome_builder | 在独立范围实现、复现和自测 |
| outcome_verifier | 独立复测真实用户路径、反例和回归 |
| outcome_reviewer | 核对实际结果，建议继续、换方法或停止 |
| outcome_github | 只读复核多张 PR、CI、版本与评审，写操作由主会话管理 |

角色是行为约定，受当前客户端权限约束。脚本检查标识、版本和状态，无法判定模型提交的证据是否真实。关键路径仍需可复现测试。旧团队的角色继续保留。v3 不会强制指定某个模型或提高并发额度。

## GitHub 和长时间运行

平时默认本地。提交本地代码、推送分支、创建 PR、允许合并与部署是不同的操作。仅在准备好上传时给出明确授权，替换方括号，例子如下。

```text
本次授权主会话把两项独立通过验收的改动分别推送到 [OWNER/REPO]，
基于 [目标分支] 创建或复用各自的草稿 PR。先核对历史和敏感文件。
检查每张 PR 最新提交的 CI、评审与冲突，失败时在剩余预算内修复并更新原 PR。
未经我确认不合并、不部署，不上传任何未达标成果和原始业务数据。
```

仍在进行的 v2 RUN 可接着用。恢复前先核对分支、工作树和已完成的外部动作。没有远端、首个提交或明确的目标仓库时，保留本地成果，避免推到错误位置。脚本不会自动合并 main 或自动启用合并。归档需要独立、明确的授权和检查，详见协作手册。

**让它定时复盘**。安装不会建立后台服务、定时触发器或外部订阅。若要无人值守地检查已有计划，可自行在支持本机项目的 Codex 定时任务里使用下面的指令，并确认项目目录、电脑运行状态、权限与额度满足要求。仅想在当前会话持续完成任务时无需定时。不要同时开两个协调者处理同一计划。

```text
OutcomeAgent v3，定时检查 [计划号]。先查本项目的进度和实际工作树。
计划暂停、已结案、额度耗尽、已有任务在运行或有未确认的远端操作时，
只报告状态，不重新分派。否则在原有总预算内最多领取一项独立任务，
完成开发和复核，写入本地进度与下一步。不得重置预算、推送、合并或部署。
```

## 环境和维护

| 环境 | 需要什么 |
|---|---|
| 全局规则、角色、手册 | macOS 系统 Bash，支持自定义子 Agent 的本机 Codex |
| 任务队列、Arena 裁决和多 PR 查询脚本 | Python 3.9 或更新版本，只用标准库 |
| 工作树及提交 | Git，建议 2.28 或更新版本，仓库已有初始提交 |
| 远端自动化 | Git 推送权限，已登录的 GitHub CLI（gh）和目标仓库权限，支持 github.com 同仓库 PR |

不依赖 Python 安装。没有 Python 时可用规则与原有 Bash 工作树，需在对话中记录，缺少脚本的持久队列和自动轮询能力。已存在 v3 队列时需先恢复 Python 再经脚本正常发布。

安装写入 `agents/*.toml` 中六个具名文件和 `outcome/` 下的配套文件，在 `AGENTS.md` 与已有非空 `AGENTS.override.md` 中替换自身标记段。兼容未修改的 v1、v2。遇到用户自行修改的旧文件或同名冲突会停止并保留现场。安装不改 config.toml、Git、项目源码或登录信息。每次变更都会保留 `outcome-backup.*` 备份和清单。升级时不覆盖单独的项目状态。使用同一份安装包重新执行会跳过未变化的文件。

**移除**。在新版解压目录执行 `/bin/bash install.sh --remove`。仅移除匹配的 v3 资产及标记块，保留其他指令、旧备份、项目队列和已有工作树。原先不存在的 AGENTS.md 可能留为空文件。需回退版本时，移除后再用对应旧包安装，不要用旧备份整体覆盖后来新增的设置。

**离线验证**。如需自行复查，在解压目录运行以下命令。测试使用独立临时主目录、本机临时 Git 仓库和模拟的 GitHub CLI。无需提供密钥。

```bash
python3 -B -m unittest discover -s tests -p 'test_*.py' -v
```

## 参考

本包是为 Codex 独立编写的工作流。参考了 Lauren Tan 的 pstack 分工、独立复核和 PR 跟进方式，不需要安装 Cursor 或 pstack。原项目中的专有命令和云端虚拟机不随包提供。

- [pstack 工作模式](https://github.com/cursor/plugins/blob/main/pstack/README.md) · [并行 PR 复核](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/autopilot-full.md) · [交给用户合并](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/autopilot-stack.md)
- [Codex 全局指令](https://learn.chatgpt.com/docs/agent-configuration/agents-md) · [子 Agent](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [工作树](https://learn.chatgpt.com/docs/environments/git-worktrees) · [长任务](https://learn.chatgpt.com/docs/long-running-work) · [定时任务](https://learn.chatgpt.com/docs/automations)
