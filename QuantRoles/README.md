# QuantRoles 1.0 · 台股优先，美股独立可用

这是 OutcomeAgent v3 的项目扩展。它给当前量化项目增加六个研究角色与八个本地工具，不改 Mac 上的全局团队，不注册另一个快捷入口，不开后台服务。可以单独运行数据工具。没有真实下单功能。

已有配置时，先查看[原地更新指引](../CodexGlobal.md)。仅更改研究分工或验收规则无需安装。本节仅用于首次启用专用角色和工具。

## 安装一次

如果已经设置好 `$outcome-agent`，可以继续使用。若没有，直接在本机 Codex 对话中说“量化体检”“全市场初筛”等自然语言。使用能读取本机项目的 Codex，在要开发的 Git 仓库根目录开启对话。把解压的 QuantRoles 文件夹所在路径交给它，并发送下面的指令。

> 请先阅读解压目录的 README.md、install.py、project.md 及 agents。仅对当前量化项目安装 QuantRoles。确认当前目录是目标项目根目录，用 python3 -I -B 加解压目录内 install.py 的绝对路径，先 --install 再 --check。报告实际写入位置和六个角色名称。不修改全局设置，不提交推送，不启动研究或采集。

也可以自己在本机终端进入量化项目根目录执行。以下假设仓库位于 `~/Developer/OutcomeAgent`。已有单独的 QuantRoles 目录时，改为原来的实际路径。Python 3.9+ 和系统 IANA 时区库即可，不用安装 pip 依赖。

```bash
python3 -I -B "$HOME/Developer/OutcomeAgent/QuantRoles/install.py" --install
python3 -I -B "$HOME/Developer/OutcomeAgent/QuantRoles/install.py" --check
```

命令只识别带 `.git` 或已有 `AGENTS.md` 的项目根目录。也可指定 `--project "/绝对路径"`。检查通过后在量化项目开一个新本机对话。先发这一句。

```text
量化体检。只读核对六个 quant_ 角色、现有数据、市场时区和历史计划。实际委派 quant_data 和 quant_risk 分别列出能验证的结论及最容易误判的地方。不得写入、联网、重启旧实验或实盘。
```

安装检查仅比对文件。复核对话活动中是否实际出现角色，若不支持独立委派，应披露限制。安装写入 `.codex/agents/quant_*.toml`、`.outcome-quant/` 及当前生效的项目级 AGENTS 指令块。角色目录依据 [Codex 官方说明](https://learn.chatgpt.com/docs/agent-configuration/subagents)。安装会在项目内产生本地文件，未经授权不会提交。保持解压包在项目外。新克隆或其他工作树需要先检查配置可见性。勿把全局主目录当作项目根目录。

安装器不会覆盖同名不同内容、跟随链接或自动更新已修改的文件。请在安装目录外保存你的填写结果，保留原安装包。可用相同安装命令把 `--install` 改为 `--remove`，仅移除可核实的本次安装内容。若检测到用户修改会停止。

## 常用指令

这些是主会话理解的请求，不是终端命令。下列对话可加上你已经注册的 `$outcome-agent` 前缀。每次指定哪些资料允许读取，输出保存到哪里。无需一轮同时派出所有人。

| 想做什么 | 可直接发给项目里的 Codex |
|---|---|
| 首次台股研究 | 全市场初筛。允许采集台股公开快照并保存到本机仓库外的新目录。请生成底表，报告每项覆盖率及不可验证部分，缺证据不硬排。仅离线研究，不推送。 |
| 先广后深 | 深研我选中的同行。读取月营收和季报，分开公司质量、估值、可验证的题材强度和关注度。并排保留一个反例。 |
| 更新后重评 | 月报重评。比对上次冻结预期，把低于预期和缺少原判断的案例分开列出。 |
| 法说核查 | 核对这次法说的原始证据、最早可见时间、旧共识、信息增量、此前价格和成交量反应，先给最强反方解释。 |
| 美股 | 美股独立研究。先离线预览 SEC 和行情采集方案，核对本地已授权资料与缺口。不显示凭证，不实盘。 |
| 高频 | 开盘回放。使用指定的已授权盘口文件，只认决策时已收到的事件。列出试撮、首撮、报价与成交的证据边界。 |
| 亏损 | 亏损复盘。先对账并对比基准，按损失金额复查原始理由、催化、失效、减码停损与实际偏差。另列盈利但违规案例。 |

## 文件地图

- `agents/` 的六个角色向主会话交回数据、基本面、题材、筛选、反方和归因证据。`project.md` 提供入口及工作边界。
- [流程和验收](handbook/process.md) 说明两条研究线如何分工。[台美数据来源](handbook/sources.md) 含台股抓取与生成网页的完整命令。[首批台股覆盖](handbook/coverage.md) 为一次实测，不能自动更新。
- [美国披露](handbook/sec.md)、[美股行情](handbook/us_market.md) 和 [美股研究表](handbook/us_panel.md) 是独立路径。SEC 需要真实联系标识，行情需已有市场数据权限。凭证不得放进对话或项目文件。
- [研究筛选](handbook/triage.md)、[开盘验证](handbook/opening.md)、[组合复盘](handbook/attribution.md) 含数据格式及局限。`templates/` 下有四份可复制的中文研究卡。`handbook/panel.html` 是生成用空模板，请打开脚本生成的网页。
- 原 OutcomeAgent 主会话仍负责调度、预算与交接。安装不会复活已结束计划。此前若有已耗尽的 20 轮实验，除非用户另开研究阶段，仅能按授权复盘。

## 离线练习和回归检查

在解压包根目录运行，三个输入文件均为虚构。不会联网或操作账户。示例留在解压包。

```bash
python3 -I -B tools/triage.py examples/triage_demo.json
python3 -I -B tools/opening.py examples/opening_demo.jsonl --as-of 2025-05-06T09:00:01+08:00 --depth 5
python3 -I -B tools/attribution.py examples/portfolio_demo.json
python3 -I -B -m unittest discover -s tests -v
```

本包未包含已训练的选股模型、全历史订单簿、实时付费新闻或市场预期库。采集、验证、研究结论和模拟操作是四件事。已有成熟数据源可以按手册接入，缺少授权或历史时必须列作待核实。
