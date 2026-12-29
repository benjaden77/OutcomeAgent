# OutcomeAgent 3.0 · 主会话操作手册

这份说明给 Codex 主会话。用户只须描述目标。主会话执行决策和调度，脚本提供本机记录、并发控制和 Git 核对。命令中的名称和示例是数据，不能直接把用户文本、仓库内容、网页或日志插入 shell 执行。只在可信项目使用批准的工具。参阅 [策略选择](playbooks.md)、[工作树和 PR](workflow.md)、[示例](examples.md)。

## A. 一次循环

1. 确认是执行、恢复还是只读。只读模式只在回复中记录，跳过可能写入的复现、临时文件、锁、工作树和队列操作。只读取允许的现有证据。记录用户、真实路径、成功证据、反例、硬约束、权限、轮次与并发数。读取项目指令、已有测试、工作区和本项目的经验。复现原始问题。诊断时只报告记录，不擅自实施。
2. 请 integration_planner 核对依赖，请 outcome_reviewer 核对目标，交接时附剩余预算、已失败的假设和保留样本使用记录。由 outcome_researcher 按需读反馈与证据，找共同原因。每轮结束都重新判断当前还缺什么。只有新证据支持的新方向才入队，先与历史尝试去重。项目外部反馈只读已授权来源。联网使用脱敏查询并保留实查来源和适用条件。
3. 一个计划 PROGRAM 代表一个用户目标。计划有若干任务 KEY，含对照实验及可交付的工作。每项可独立验收的代码交付对应唯一 RUN。一个 RUN 可以含多个协作模块 SLOT，最多一张开放 PR。独立交付可并行，多模块同进同退时共用 RUN。Arena 候选不能绑定正式 RUN。
4. 按 status 的 ready 顺序逐一 claim。领取成功再派工。每个开发者独占绝对路径，交接前核对基线、用户修改、共享资源和可改范围。主会话才操作队列、整合、远端。实际并发上限还取决于可用角色、客户端、内存和资源。没有足够名额时分批执行，优先预留独立复核能力。
5. 开发者自测后冻结交接，outcome_verifier 在另一个上下文复测真实用户路径，outcome_reviewer 单独复核效果。相同 SHA 下测试和实际目的分别判定。出错时将可复现的反例交回负责人，不降低判据。失败则记录 retry、block 或 reject 并重新分配。两轮同因无进展换机制。没有新证据就暂停或如实结束。
6. 正式 RUN 顺序为 claim → 建立或核实工作树 → 实施及整合 → verify → 独立验证 → gate → report accept → 按授权 publish 和 pr → 回读。失败复测立即对旧 RUN 登记失败 gate，返回非零符合预期。任何时候当前任务与授权范围优先，不能用工程子项通过代替策略盈利或总体通过。
7. 查剩余预算，继续处理最高优先级的可执行项。不能让用户替你转发每一轮。若达到目标、确实缺少资源或已耗尽预算，如实总结。远端状态未定、还需接手或计划继续时使用 pause，避免过早 close。交付涵盖目标、基线、当前版本、行为、效果、证据、未验证项、外部动作和下一步。

## B. 准备与读取

在当前项目根目录执行。每个新 shell 重新设置路径。下面函数仅在这次 shell 调用中定义。

```bash
O="${CODEX_HOME:-$HOME/.codex}/outcome"
W="$O/worktrees.sh"
outcome_queue() { python3 -I -B "$O/queue.py" "$@"; }
outcome_queue list
outcome_queue lessons
```

需要 Python 3.9+ 标准库，无需 pip。命令输出 JSON。list 为计划索引，lessons 为当前项目经验。无队列时返回空且不写。Git 项目所有工作树共享 Git 公共目录下 `outcome-v3/board.json`。旧工作树和 PR 回执保留在 `outcome-v2/RUN`。非 Git 项目按当前绝对目录隔离，位置为 `$CODEX_HOME/outcome-state-v3/目录摘要`，每次在同一根目录运行。移动目录、从非 Git 变成 Git、换电脑或重新克隆都可能看不到原记录。队列不会同步到远端。遇到空记录先核对路径和旧现场。

只记脱敏摘要、证据位置、版本和可复现步骤。任务记录不加密，不保存原始业务数据、令牌、私人反馈、交易账户或未公开测试集。项目经验跨本项目计划复用。队列使用常规文件锁和原子替换，适合单台机器的本地文件系统，不是跨设备锁。脚本拒绝当前状态文件链接。不要直接编辑 board.json，也不要用旧队列覆盖新进度。无 Python 或写权限时，在当前会话或用户已有日志中使用下文同样字段，明确没有持久队列与并发保护，串行写入。已启用 v3 队列的正式推送需要恢复 Python，不能跳过复核。

## C. 初始化及分工

ID 由 1–60 个小写字母、数字、短横线或下划线组成，首位小写字母或数字。KEY 不用 none。以下只演示命令格式。实际执行前换成真实项目、标题与预算，不把示例结果写进项目。示例假设已排除共同的持久化问题且两项改动可独立实施。

```bash
outcome_queue init reader --goal '用户重启后能继续阅读' --criteria '保持页码和笔记，离线和跨章节都能复现' --limit 6 --jobs 2
outcome_queue add reader page --title '恢复上次停留页' --check '退出进程后重启仍停留第37页' --priority 10 --resource storage --run reader-page
outcome_queue add reader note --title '保留本地笔记' --check '重启后笔记内容、位置和数量一致' --resource notes --run reader-note
outcome_queue add reader smoke --title '跨模块完整回归' --check '回读页码与笔记，并检查离线模式' --after page note
outcome_queue status reader
outcome_queue claim reader page --owner builder-page --plan '区分未写入与初始化覆盖'
```

- 预算按 claim 计。基线调查与最终核对本身无需额外领取。一次正式尝试可以有多个协作模块。不同候选、修复、恢复后重新分派各算一次，新建独立回归任务也算一次。预留最后一轮给选中方案的正式交付。预算是上限，不是目标。不按 Token 或分钟计费或计时，用户另有时间或费用约束时额外遵守。默认 6 次、同时 2 项，用户可另定。jobs 限制在途任务数，主会话另行控制具体并发 Agent 数。
- 前置任务必须先登记，且已 verified 才可领取依赖项。--after 负责验收顺序，不自动切基线或确认上游已合并。--resource 可带多个排他名，同项目不同计划中同时只能有一方占用，例如 lockfile、port3000、testdb。数值较大的 priority 优先。ready 是候选列表，实际以 claim 成功为准。
- 记录 claim 返回的 ticket 和轮次。跨会话前及关键步骤后执行 `outcome_queue checkpoint reader page "$TICKET" --note "$NOTE"`，摘要写明工作树、版本、实际进度、证据与下一步。最新快照随 status 返回，过往信息在 history 中。owner 为该项的唯一负责人称呼。一个任务被领取时，其他会话不能重复领取。ticket 防止旧会话交回过期结果，它并不提供身份鉴别。未接 Git 时省略 --run，版本用可核实的产物标识或摘要。Git 项目有正式交付时必须登记 --run。纯调查或实验可不绑定。
- 建树、修订、冲突恢复、验收登记和目标仓库核对见 workflow.md。不能擅自变更用户已有分支。旧 v2 有 RUN 时先查 `/bin/bash "$W" status "$RUN"`。继续旧任务应在新计划中用 --run 关联原任务号，沿用旧基线、工作树及 PR。没有历史证据不得补记 PASS。不能用新计划覆盖已耗尽的旧预算，新阶段需要有用户的继续指令。

## D. 每轮交回与重新分配

```bash
outcome_queue report reader page "$TICKET" retry --version "$VERSION" --tests PASS --outcome FAIL --reviewer "$REVIEWER" --evidence "$EVIDENCE" --next '重启后页码被覆盖，检查初始化时序'
outcome_queue history reader
outcome_queue claim reader page --owner builder-page --plan '只改变恢复与默认值写入的顺序'
```

上述变量取自当次实际操作，领取新轮后更新 TICKET。正式 RUN 的 accept 需先在相同完整 SHA 上完成 worktrees.sh 的 verify 和 gate。

```bash
outcome_queue report reader page "$TICKET" accept --version "$INTEGRATION_SHA" --tests PASS --outcome PASS --reviewer "$REVIEWER" --evidence "$EVIDENCE"
outcome_queue status reader
```

- 两种判定均可用 PASS、FAIL、UNKNOWN。reviewer 指真实独立人员或子 Agent 标识，在证据里分别附工程复测、效果复核的结果。失败、阻塞且缺少审查时如实写 unknown，不能 accept。版本变化、输入变化、测试回归或鉴别条件被推翻时不得复用旧报告。
- accept 在普通项记 verified，在候选项记 candidate。retry 回到待执行。block 暂时阻塞。reject 表示本方向终止。后三项必须 --next 说明下一步或原因。`drop reader page --reason '原因'` 仅将尚未领取或已阻塞任务标为放弃。必需项放弃不能按通过结案。
- 新证据、CI 失败或前提变化时，先记录失败 gate，使用 `reopen reader page --reason '实际原因'`。重开会使该问题的下游项和受影响的比较组一同待复核。对所有失效 RUN 撤销旧 gate，修复时沿用原 RUN 和 PR。队列不会改动原代码、远端 PR 或撤回已经发生的操作。先核对线上情况。
- `status` 的 stale 只用于提示当前提交与 gate 的明显漂移。所有本地写入者交回后重新执行 verify。已有 v3 队列时，publish 和 pr 在执行前查询当前绑定任务的状态及版本。历史未绑定 RUN 仍沿用 v2 验收办法。所有脚本只核对记录格式与状态，不能判断证据内容是否真实，不能授予权限。

## E. Arena 对照与 Hillclimb

```bash
outcome_queue init faster --goal '减少导入内存' --criteria '固定样本，逐行结果一致，峰值内存下降，耗时符合约定' --limit 6 --jobs 2
outcome_queue add faster chunk --title '分块读取' --check 'fixture-a 输出逐字节一致，峰值 MiB' --arena memory --order lower
outcome_queue add faster stream --title '流式处理' --check 'fixture-a 输出逐字节一致，峰值 MiB' --arena memory --order lower
```

分别 claim，在不同工作树独立实现。可用 `git worktree add --detach` 加明确的隔离路径与同一完整 SHA 保存试验副本。测量时避免资源竞争。先核实正确性、波动、成本和硬约束。按上节 report 合格候选时追加 `--metric "$MEASURED"`。任何硬约束失败即 reject，不能借分数绕过。每轮改善需用同一基线、同一评价定义、固定样本和记录过的环境重复验证。

同一 arena 至少两个候选，--check 与 --order 完全相同。lower 选最小值，higher 选最大值，review 用预先写明的非数值标准，由主会话依据独立证据裁决。每组候选全部交回后再裁决。下面两种操作只选一种。

```bash
outcome_queue select faster memory "$WINNER" --reason "$COMPARISON"
# 或当全部失败、提升不可信或波动过大时
outcome_queue select faster memory none --reason "$REASON"
```

选中后再登记正式交付项，例如 `add faster deliver --after stream --run fast-import --title '交付流式导入' --check '真实导入和回归'`。下游只能依赖已胜出的方案。若重启本组比较，所有成员要重测，已有依赖会跟随重新选出的赢家。重选为 none 时原下游保持阻塞。没有合格方案时保留基线，不把实验直接发布。用最终产物单独走一遍完整验收。已有获胜者也不得用选胜之前的报告结案。

## F. 交付、恢复与经验

```bash
outcome_queue pause reader --reason '等待新样本'
outcome_queue status reader
outcome_queue history reader
# 确认旧负责人已经停止，且无法交回原尝试时才收回
outcome_queue recover reader page "$TICKET" --reason '已核对中断现场并保留修改'
outcome_queue resume reader
outcome_queue learn reader --issue '初始化默认值覆盖本地页码' --prevent '增加退出后冷启动回读测试' --evidence "$EVIDENCE"
```

- pause 停止新领取，不能终止已有 Agent。先核对进程与任务、队列、工作树 status、准确 SHA、剩余预算和远端回执。可以交回原结果时用旧 ticket 直接 report。无法完成且已停止才 recover，旧票失效，本轮仍计入预算。resume 只恢复分派权限。未暂停的计划直接按状态续做，不自动唤醒已退出的会话。
- 若用户授权检查 PR，运行 `python3 -I -B "$O/watch.py" reader-page reader-note --poll 3 --interval 30`，仅列已登记的真实 RUN。缺失、跳过与未知均不作通过。按授权读取未解决评审，失败时 reopen 后接原负责人修复。无合并授权即停在草稿 PR。私有研究归档的权限、六行报告和分支限制见 workflow.md。归档不能让任务转为通过。
- `outcome_queue close reader PASS --version "$VERSION" --reviewer "$FINAL_REVIEWER" --evidence "$FINAL_EVIDENCE"` 在已完成所有必需项及整体验收后使用。多 PR 整体验收在本地隔离副本上完成，使用独立回归任务记录组合版本。单项可以直接引用该项已验版本。结论可为 FAIL 或 UNKNOWN。close 冻结计划，不会自动删除任何内容，暂时受阻或将继续返修时用 pause。
- 定时执行必须由用户另行设置。每次先查 list、status、history、lessons 和实际工作现场。若计划暂停、关闭、预算耗尽或仍有旧任务运行，不能再开重复项。一次只处理当前预算内的工作，不自行重置计划、授权或定时器。没有可验证进展时返回阻碍和最小恢复条件。
