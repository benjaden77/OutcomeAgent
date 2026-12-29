# QuantLab · 离线量化方法库

第 14 版 · 2026-12-28　|　台股优先，美股独立适用。当前交付范围是构建方法。不会启动策略、行情下载、下单、后台任务或 Git 操作。本目录与原 QuantRoles、全局 OutcomeAgent 并列，独立移动即可使用。保留整份目录的相对路径。

## 全流程复核

[复核总表](PIPELINE.md#review)　[高频](PIPELINE.md#audithf)　[中频](PIPELINE.md#auditmf)　[共用](PIPELINE.md#auditboth)　[数据交接](PIPELINE.md#intake)　[仍待验证](PIPELINE.md#residual)

在「端到端流程」点「全流程复核」。24 条记录列出原问题、修订、手算反例、所需证据及主责。10 条主线复核了 70 处相邻方法关系。查阅时区分直接引用和实际实现。当前仅变更文档及其只读索引，计算、采集及交易行为未变。

## 端到端量化研究流程整合

[完整交接手册](PIPELINE.md)　[36 张交接卡](pipeline.csv)　[完整定义与反查](pipeline.json)　[离线交互页](methods.html)

从 HF02 挂单首成或 MF03 公告后收益进入。高频与中频各 18 个阶段，按 10 个既有方案替换时钟、标签、模型和方法入口。逐阶段核对输入、产物、证据主责、独立复核、验收与返工。标签和特征可并行，先定时间折再筛选。回测时钟反复调用决策、组合和模拟撮合。预算已尽或风险不明时先检查停止和保护条件。

用 plan.py pipeline QF10 查已受理零成交，QF11 查有成交但报表为零，roles 查原六个研究角色。原有 885 个编号可反查。交互页中的条件选择只解释当前示例，不创建后台任务，不恢复历史实验。

## 实盘监控与持续优化

[公式、判据与报告模板](MONITOR.md)　[36 张双频方法卡](monitor.csv)　[80 项方法及 287 个对象索引](monitor.json)　[离线交互页](methods.html)

高频按事件核对库存、回报、延迟和执行差。中频按调仓与完整持有期对照净值、基准、业绩披露和因子表现。用 YX01 区分成本与毛优势，用 YX04 区分市场构成和同类表现，用 YX08 复核重训条件，用 YX10 评估经济退出。用 plan.py monitor 加特征、标签、模型、实盘部署、模拟验证或稳健性方法编号反查。所有算例均为合成数据，不运行策略、重训或部署。

## 实盘交易与生产环境部署

[完整公式与运维手册](PRODUCTION.md)　[36 张双频方法卡](production.csv)　[全部 78 项](production.json)　[离线交互页](methods.html)

高频 18 张卡追踪行情、有效期、委托在途风险、逐笔库存和主备隔离。中频 18 张卡跟踪调仓批次、可卖量、跨币种交割与次日交接。另含 4 组券商 API 对照、10 项订单与资金规则、10 项系统容错方法、10 项生产管控和 8 个离线算例。先看 ZX02、ZX03、ZX07，从 ZH08 反查高频报单超时，从 ZM12 核对交割缺口。plan.py production 只读查方法，不连接券商，也不改变运行环境。

## 模拟交易与实盘上线前验证

[完整公式与评审表](PAPER.md)　[36 张双频方法卡](paper.csv)　[全部 74 项](paper.json)　[离线交互页](methods.html)

高频 18 张卡追踪每次可见行情、影子决策、虚拟撤改、队列、成本与库存。中频 18 张卡跟踪股票池、财报、模拟调仓、跨日持仓、权益与汇率。另含 10 项共用规则、10 项漂移监测、10 项上线前验收与 8 个交互算例。WX03 比较数量和价格损失，WX06 拆解回测差异，WX08 解释为什么盈利仍可能被阻断。用 plan.py paper 只读查方法，保留原有研究入口。不会接入行情、提交委托或改变账户状态。

## 策略稳健性与统计显著性验证

[完整公式与终检逻辑](ROBUST.md)　[38 张双频方法卡](robust.csv)　[全部 78 项](robust.json)　[离线交互页](methods.html)

高频 18 项核对消息时钟、队列、时延、交易日依赖与成交覆盖。中频 20 项核对财报时点、持有期重叠、日期截面、参数与组合容量。另有 8 项共用设计、16 组统计方法、8 项独立验收和 8 个合成算例。用 RX01 观察前向切分，用 RX02 查多重尝试，用 RX03 看参数平台，用 RX05 查模拟精度。通过训练切分、验证步骤、回测、绩效、组合和执行编号均可反查。`plan.py robust` 仅查方法，不会执行回测、检验、重抽或模拟。

## 回测系统与绩效归因

[事件顺序、公式和报告要求](BACKTEST.md)　[38 张方法卡](backtest.csv)　[全部 78 项](backtest.json)　[离线交互页](methods.html)

高频 18 张卡按事件重建队列、库存和逐笔损益，中频 20 张卡按持仓期核对净值、行业选股和基准。共用 8 项规则、16 组指标、8 项零成交诊断及 8 个合成算例。打开「回测与归因」，先看 BX01 比较盈利来源、BZ01 排查零成交、BX03 核对交易成本。可用原有 29 张决策卡、38 张组合卡和 35 张执行卡反查。`plan.py backtest` 仅提供方法定义，不执行策略或启动历史回放。

## 投资组合构建与风险管理

[完整公式与逐步核对](PORTFOLIO.md)　[38 张方法卡](portfolio.csv)　[完整索引](portfolio.json)　[离线交互页](methods.html)

高频 18 张卡管理多策略共享额度、真实库存、待撤风险与退出时限。中频 20 张卡管理策略资金、相关性、风险平价、Kelly、动态降杠杆与再平衡。两条路线共用 8 项账户规则，另附 12 个极端情景与 8 个合成算例。先看 PX01 核对同名持仓，PX02 比较等资金与等风险，PX06 查看停牌后目标不可行的原因。可由 29 张决策卡、35 张执行卡及 12 个场所编号反查。默认多头现货与现金。仅查询方法，不读取实仓，不启动优化器。

## 交易执行与市场撮合模拟

[完整方法与事件顺序](EXECUTION.md)　[35 张方法卡](execution.csv)　[完整索引](execution.json)　[离线交互页](methods.html)

高频 18 张卡解释逐笔或按档数据、排队、成交分布、延迟与市场冲击。中频 17 张卡解释 K 线可用边界、容量、拆单、实现价格及费用归因。另有 8 项共用规范、12 项市场条件和 8 个合成算例。可从原有 29 张决策卡反查。未直接参与执行的预测标签先通过上游决策转换。只读方法，不运行撮合程序。

## 预测到决策

[逐项公式和对账方法](DECISION.md)　[决策卡表](decision.csv)　[完整目录](decision.json)　[离线交互页](methods.html)

从高频 13 张或中频 16 张卡进入，可通过 66 个标签和 37 种模型及方法反查。另有 7 项共用规则、6 个合成算例及 9 项台美市场条件。先核对时钟和分母，再评估交易、持仓和退出。以合成数字解释零成交、逆向选择、待撤额度、跳空和费用归因。只读方法，不读取预测文件，不生成真实交易指令。

## 训练与验证

[完整手册](TRAINING.md)　[66 个目标](training.csv)　[184 项特征反查](feature_training.csv)　[37 张模型卡与参数](model_training.csv)

打开 methods.html，选择高频或中频，查目标、时间切分、模型调参或防泄漏。可按特征键和模型编号反查。只读查询不访问行情、拟合模型或运行策略。LH01 与 LM01 延用已有基线接口，其余任务与完整嵌套验证仍是设计。详情见 training.json。

## 预测目标与标签工程

[高频与中频完整公式](LABELS.md)　·　[标签定义表](labels.csv)　·　[离线交互页](methods.html)

高频 28 张，中频 38 张。打开「如何选标签」按问题检索。先选择目标和期限，再用筛选验证检查特征。原程序的高频三分类对应 LH01，中频基准超额收益对应 LM01。其余为方案定义，尚未接入标签生成和训练。模型卡只说明所选算法或适配方向。

## 特征筛选与验证

[查看判断步骤、合成对照与证据字段](SCREENING.md)　·　[184 项验证清单](screening_map.csv)

确定标签后进入筛选验证页。台股、美股分别处理。高频 78 项和中频 106 项有各自的目标与时间结构，未用市场数据评分。FS01 至 FS06 依次检查质量、单项关联、可替代性、固定模型依赖、重训增量与最终复核。screen.py 接受预先同步的内存表，不自动接入行情。默认不作可安全移除的判断。

## 第一入口 · 不需要行情

双击 [methods.html](methods.html) 查阅方案、特征、模型与资料。在 Mac 的 QuantLab 目录运行下面任一行也可查询。plan.py 只读随包的说明文件，Python 3.10+ 标准库即可。各命令互相独立，给出中文 JSON。

```bash
python3 -I -B plan.py list
python3 -I -B plan.py pipeline
python3 -I -B plan.py pipeline review
python3 -I -B plan.py pipeline AH07
python3 -I -B plan.py pipeline AM02
python3 -I -B plan.py pipeline AC05
python3 -I -B plan.py pipeline hf
python3 -I -B plan.py pipeline mf
python3 -I -B plan.py pipeline HF02
python3 -I -B plan.py pipeline MF03
python3 -I -B plan.py pipeline QH12
python3 -I -B plan.py pipeline QM04
python3 -I -B plan.py pipeline QF10
python3 -I -B plan.py pipeline roles
python3 -I -B plan.py pipeline quant_risk
python3 -I -B plan.py pipeline faults
python3 -I -B plan.py pipeline LM39
python3 -I -B plan.py monitor
python3 -I -B plan.py monitor hf
python3 -I -B plan.py monitor mf
python3 -I -B plan.py monitor YH03
python3 -I -B plan.py monitor YH07
python3 -I -B plan.py monitor YM07
python3 -I -B plan.py monitor YM13
python3 -I -B plan.py monitor YC08
python3 -I -B plan.py monitor YK07
python3 -I -B plan.py monitor YK10
python3 -I -B plan.py monitor YG02
python3 -I -B plan.py monitor YG07
python3 -I -B plan.py monitor YG11
python3 -I -B plan.py monitor YX04
python3 -I -B plan.py monitor YX10
python3 -I -B plan.py monitor hf_ofi_l1
python3 -I -B plan.py monitor ctx_eps_surprise
python3 -I -B plan.py monitor LM39
python3 -I -B plan.py monitor H09
python3 -I -B plan.py monitor ZH17
python3 -I -B plan.py monitor WM16
python3 -I -B plan.py monitor RM20
python3 -I -B plan.py production
python3 -I -B plan.py production hf
python3 -I -B plan.py production mf
python3 -I -B plan.py production ZH08
python3 -I -B plan.py production ZM12
python3 -I -B plan.py production ZC05
python3 -I -B plan.py production ZV01
python3 -I -B plan.py production ZV02
python3 -I -B plan.py production ZV03
python3 -I -B plan.py production ZV04
python3 -I -B plan.py production ZK06
python3 -I -B plan.py production ZG10
python3 -I -B plan.py production ZX02
python3 -I -B plan.py production WH08
python3 -I -B plan.py production WM16
python3 -I -B plan.py production PH07
python3 -I -B plan.py production EM11
python3 -I -B plan.py production BM12
python3 -I -B plan.py paper
python3 -I -B plan.py paper hf
python3 -I -B plan.py paper mf
python3 -I -B plan.py paper WH08
python3 -I -B plan.py paper WM11
python3 -I -B plan.py paper WC05
python3 -I -B plan.py paper WK05
python3 -I -B plan.py paper WG10
python3 -I -B plan.py paper WX03
python3 -I -B plan.py paper WX08
python3 -I -B plan.py paper RH05
python3 -I -B plan.py paper BM12
python3 -I -B plan.py paper PH07
python3 -I -B plan.py paper EM11
python3 -I -B plan.py robust
python3 -I -B plan.py robust hf
python3 -I -B plan.py robust mf
python3 -I -B plan.py robust RH07
python3 -I -B plan.py robust RM13
python3 -I -B plan.py robust RC02
python3 -I -B plan.py robust RK14
python3 -I -B plan.py robust RG08
python3 -I -B plan.py robust RX01
python3 -I -B plan.py robust HA
python3 -I -B plan.py robust T2
python3 -I -B plan.py robust BM15
python3 -I -B plan.py robust BK16
python3 -I -B plan.py robust PH04
python3 -I -B plan.py robust EM11
python3 -I -B plan.py backtest
python3 -I -B plan.py backtest hf
python3 -I -B plan.py backtest mf
python3 -I -B plan.py backtest BH15
python3 -I -B plan.py backtest BM10
python3 -I -B plan.py backtest BC06
python3 -I -B plan.py backtest BK15
python3 -I -B plan.py backtest BZ01
python3 -I -B plan.py backtest BX01
python3 -I -B plan.py backtest DH05
python3 -I -B plan.py backtest PM10
python3 -I -B plan.py backtest EM11
python3 -I -B plan.py portfolio
python3 -I -B plan.py portfolio hf
python3 -I -B plan.py portfolio mf
python3 -I -B plan.py portfolio PH04
python3 -I -B plan.py portfolio PM10
python3 -I -B plan.py portfolio PC05
python3 -I -B plan.py portfolio PX02
python3 -I -B plan.py portfolio PS12
python3 -I -B plan.py portfolio DM16
python3 -I -B plan.py portfolio EH08
python3 -I -B plan.py portfolio EV01
python3 -I -B plan.py execution
python3 -I -B plan.py execution hf
python3 -I -B plan.py execution mf
python3 -I -B plan.py execution EH08
python3 -I -B plan.py execution EM11
python3 -I -B plan.py execution DH05
python3 -I -B plan.py execution DM16
python3 -I -B plan.py execution LH21
python3 -I -B plan.py execution EC07
python3 -I -B plan.py execution EX01
python3 -I -B plan.py execution TW
python3 -I -B plan.py execution US
python3 -I -B plan.py decision
python3 -I -B plan.py decision hf
python3 -I -B plan.py decision mf
python3 -I -B plan.py decision DH06
python3 -I -B plan.py decision DM13
python3 -I -B plan.py decision LH21
python3 -I -B plan.py decision LM03
python3 -I -B plan.py decision M03
python3 -I -B plan.py decision K05
python3 -I -B plan.py decision X03
python3 -I -B plan.py decision G03
python3 -I -B plan.py training LH21
python3 -I -B plan.py training LM06
python3 -I -B plan.py training hf_ofi_l1
python3 -I -B plan.py training M03
python3 -I -B plan.py training T5
python3 -I -B plan.py label
python3 -I -B plan.py label hf
python3 -I -B plan.py label mf
python3 -I -B plan.py label LH21
python3 -I -B plan.py label LM39
python3 -I -B plan.py screen
python3 -I -B plan.py screen FS05
python3 -I -B plan.py screen mf_return_1
python3 -I -B plan.py route MF04
python3 -I -B plan.py route HF01
python3 -I -B plan.py feature hf_mid_accel
python3 -I -B plan.py model H03
```

[离线完整手册](reference.md) 按行列出 184 项特征和 37 张方法卡。[特征表](features.csv) 可用 Excel 打开。JSON 入口为 pipeline、monitor、production、paper、robust、backtest、portfolio、execution、decision、training、labels、screening、routes、features、models、sources、glossary 和 core。查询脚本不读取用户数据，不会隐式调用 run.py。

## 两种频率，三种问题

| 问题 | 数据和时钟 | 要交付的量 | 不能替代的验证 |
|---|---|---|---|
| 哪些公司有研究价值 | 历史可见股票池、财报版本、题材与公告 | 同期相对分数、基准超额收益或事件意外程度 | 行业及流动性匹配、幸存者偏差检查 |
| 未来方向怎样 | 连续竞价快照、真实主动成交或已收盘 K 线 | 概率向量、回归值、排序与不确定性 | 概率校准、不同时间段与不同证券上是否稳定 |
| 订单能否成交 | 订单生命周期、队列与市场事件 | 指定时限的成交概率、等待时间、成交后 markout | 真实撮合重建、延迟、成交成本与容量。这些在本版只做接口设计 |

高频的交易事件时钟、固定秒时钟分开。中频支持收盘确认后的等距 1、5、15、30 分钟等 K 线，亦可在另一个任务中使用连续交易日。一次调用只接受一个市场、一个时钟和一套币种口径。台湾与美国分别维护交易日历、竞价阶段、停牌状态、股票历史身份、公司行动及成本参数。盘前试撮、开盘首撮与连续撮合不得混算。HF04 只描述盘前所需字段，不能直接套用连续盘口代码。

## 从曲线到模型输入

**一维。** M 是最优买卖价的均值，h 是相邻两次有效观测的秒数。取 vₜ=10⁴·ln(Mₜ/Mₜ₋₁)/hₜ，aₜ=2(vₜ−vₜ₋₁)/(hₜ+hₜ₋₁)。用区间中点距离处理不等间隔。等距 K 线用 Δln C 和 Δ²ln C，单位为每期。对 100、102、103 这组合成价，最新速度约 +97.56 bp/期，加速度约 −100.46 bp/期²。速度仍正，负加速度仅表示增速变慢。对数标度便于跨价格比较。方向也可能来自买卖价反跳、离散跳动或异常记录。

**降噪。** 只用最后七个闭合观测。以当前为 j=0，在 −6…0 上最小二乘拟合 ln Cₜ₊ⱼ≈a+bj+dj²。取 b 和 2d 作为尾端的一阶及二阶导数。比较原始差分与拟合导数，不能用对称窗口、未来报价插值或整段滤波估计实时特征。

**二维。** r=Δln C，u=Δln(1+V)。有向面积 A=rₜ₋₁uₜ−uₜ₋₁rₜ 反映量价变化方向的旋转，同向放量、缩量上涨、放量下跌需结合原始符号判断。盘口挂量差 I=(B−A)/(B+A) 衡量显示深度。真实主动买卖量差 F=(U−V)/(U+V) 衡量成交。I 与 F 不同源。I·F 为正只说明同向。缺少成交方向时保留缺失，不能从价格涨跌冒充主动方向。

**三维。** x=(r,u,F)。过去 20 期逐列中心化、标准化，R 为相应相关矩阵。λ₁/Σλ 衡量共同成分集中度，(Σλ)²/Σλ² 衡量有效维数。异常距离 D=√(zᵀ(Rₜ₋₁+0.05I)⁻¹z) 使用不含当前行的历史均值、标准差与矩阵。D 大仅表示组合罕见。矩阵的第一主轴不自带多空方向。常数列、缺失维度、窗口不足均留空。正则系数 0.05 为可更改工程设定。

**五档及更多维。** 每档按价位变化估计净订单流。形成 16 次变动 × 5 档的归一化流量矩阵，列中心化后计算谱集中度和有效维数。与单档、五档总和分别比较。快照差会丢失中间的新增、撤销和成交。不同档位价格移动也会改变档位含义。输入形状可为单期 D 维表、B×T×D 因果序列、B×T×5×4 盘口张量或按可见时点组织的 N×D 股票截面。B 是样本批数，T 是观测数，N 是个股数。序列与图模型仅给出设计，当前代码输出表格 X。

**慢变量。** 先按历史证券标识、信息实际可见时刻和报告版本做向后匹配。冻结原始预测，建立公司质量、现金流、估值、消息扩散、关注程度与预期差。在 MF02 中先匹配规模、行业、流动性和预期差，再比较相同题材强度下关注度不同的两组。若信息渠道变少，低讨论量不能当作低关注。已有台股底表是静态快照，不作为历史可见财报。市场共识和价格已反映程度需要单独证据。

## 输入合同与质量检查

- CSV 使用 UTF-8。必需列 market、symbol、session、ts、available_at。symbol 按字符串读，保留前导零。ts 是发生或 K 线结束时刻，available_at 是行情和该行信息已到达且可用于决策的时刻。时间写为带偏移的 ISO 8601。失去原始接收时间时，必须在上游记录假设及延迟敏感性。
- session 是可连续滚动且唯一的区段 ID。高频同一代码必须按当地交易日、阶段、停复牌与断流分段。日线允许多天共用一个连续段。若以日为段，分钟标签不会跨夜。上游先核对数据商序号和日历，程序无法从两个时点间距单独证明是否丢包。相同标的同一时刻多条消息须先按可见顺序还原，禁止排入下一条记录的内容。
- 高频必需价格 bid1…bid5、ask1…ask5，数量 bq1…bq5、aq1…aq5。买价递减、卖价递增、各档均正且买一低于卖一。只用于完整连续盘口。固定秒与事件帧不可混合。样本时钟与交易所时钟应单独记录。
- 中频必需 open、high、low、close、volume。可加 turnover 成交金额，须与股数及 OHLC 口径一致。benchmark 为同市场同时间基准收盘，只有构造超额收益标签时必需。停牌、除权、拆股和现金分配由上游按当时已知版本处理。零量时不要伪造价格。
- 两种频率均可选 buy_qty、sell_qty。表示本期或 (上一帧, 当前帧] 内真实主动成交买量和卖量，必须配对。未知就同时留空，观测到无成交才同时填零。未分类量不能随意分配。中频两者合计不得超过 volume。
- 同期截面按市场、ts、available_at 精确匹配，有效样本少于 5 留空。异步源必须先按共同决策截点生成历史可见的面板，不得把全部股票都强行标成最早到达。交易不活跃、数据未覆盖与确认为零各自记录。
- 缺少关键字段、非有限数、锁盘、交叉盘口、非法价格范围、重复时点、提前可见、主表夹带标签等情况中止。源数据的真实性、权限、完整性及是否适用仍由上游审计。只接收获准使用的资料。

中频扩展输入，全部可选。请按证券、所属报告期或事件及数据版本提前逐行对齐。
每项必须在该行 available_at 之前或当时公开并到达。时钟为含 Z 或 UTC 偏移的 ISO 8601 时间。
同组时钟代表整组观测最晚可用时间，不是财务期末。勿把后来修订值回填。未覆盖记缺失，不能填零。
- fund_at 配 revenue 营收、revenue_py 上年同期营收、gross_profit 毛利、operating_income 营业利益、net_income 净利、cfo 经营现金流、avg_assets 同期平均资产、total_debt 期末有息债务、total_assets 期末总资产、eps_ttm 过去十二个月每股盈余。除单独注明项外用同一会计区间和合并口径，禁止混配月营收与季度损益。
- forecast_at 配 eps_ntm 未来十二个月每股盈余预测。用当时可获得版本，与收盘价同币种、同拆股口径。
- reported_at 配 eps_actual 当次公告实际 EPS，consensus_at 配 eps_consensus 同一事件同会计口径的冻结预期。前者用首次公告时刻，后者为共识可用时刻，须严格早于公告。若实际数据有接收延迟，仅在数据已收到的样本行提供实际 EPS。财报版本与事件 ID 必须由上游核对。
- news_at 配 actors 和 actors_prev 本期及上期去重参与者数、stories 去重消息数、channels 触及的独立渠道数、channels_total 实际监测的渠道数、theme_confirmed 获独立业务证据的题材公司数、theme_eligible 可比题材公司总数、positive 与 negative 及 neutral 正负中性分类数（穷尽 stories）。first_seen_at 可选，表示同一事件最早可核实的可见时刻。计数采用固定等长窗口、同一来源覆盖及去重规则，记录分类器版本。中断或覆盖异常时置空。
时间校验不能证明原始数据的真实性或来源完整。跨行业、跨市场分别比较，不能把关注代理直接当作市场总人数。

## 标签、模型输出及验证边界

1. 高频连续盘口。m=(bid1+ask1)/2，q=10⁴·(mₜ₊ₕ/mₜ−1)。当 q 小于 −δ、落在闭区间 [−δ,δ]、大于 δ，分别标记 0、1、2。δ 是研究者事先冻结的 bp 死区，默认 0 仅用于接口检查。h 指帧数，只有一秒等距数据的五帧才是五秒。若数据到达已不早于目标市场时刻，该标签丢弃。
2. 中频超额收益。用 t 期全部已可见信息，起点为下一根结束价，终点为其后 h 根结束价。y=(Cₜ₊₁₊ₕ/Cₜ₊₁−1)−(Mₜ₊₁₊ₕ/Mₜ₊₁−1)，这里 M 是基准指数。若 t 行在起点之前尚未收到，或窗口跨段，标签缺失。价格仅为研究标记，未假定可按该价成交。
3. 模型输入只允许字典白名单，标签代码单独维护。X.csv 不含 y、未来价格或证券代码衍生特征。y.csv 记录标签、outcome_at 与 label_end。前者是目标发生时间，后者是标签最早可得时间。标签以后的行不能进入本期特征。按 market、symbol、session、ts、available_at 一对一关联。
4. 数据按 available_at 升序切分，所有同时可见的股票保持在同一折。K 折扩展窗口使用 K+1 段，训练只保留 label_end 严格早于验证段第一时点的行。预处理、空列剔除、特征筛选及调参只能在训练期内部完成。全期覆盖与相关表只做事后诊断。相关系数接近 1 不等于两列经济含义相同。
5. 四个程序入口对应五张基线卡。naive 为训练期先验或均值。linear 对高频使用 L2 多项逻辑回归、对中频使用 Ridge。hist 为 sklearn 直方图提升树，extra 为极端随机树。linear 用训练中位数和标准化，extra 用训练中位数，hist 原生处理缺失。训练期完全空的列剔除。报告每折实际使用列和样本数。样本不一致时须限制到共同覆盖区间再比较。
6. 高频输出三类概率和预测类别。优先检验对数损失、Brier、平衡准确率和校准。中频输出连续小数，比较 MAE、RMSE 和按时点平均的 Spearman Rank IC。无差异的排序、有效股票不足三只时保留缺失。报告不同时间段的符号与不确定性。两任务不可用同一个得分替代。
7. 未来验证按预先声明的特征组进行消融。在相同样本比较价格、加成交量、加主动流、加多维矩阵、加财报事件，同时记录移除各组的边际变化。与简单对照配对。跨时点标签有重叠，不能当独立观测。uncertainty.py 提供分折循环块重采样，仅描述冻结预测的不确定性，未经多重比较校正。最终未见区间由研究者单独隔离，不传给开发阶段。试过的模型和阈值全部登记。
8. 方向模型、成交模型及交易收益各自验收。将来若要核算收益还需验证可执行时刻、费用、延迟、排队、部分成交、容量和逆向选择。要求产生成交的代表性回测窗口在完整日志下零成交判失败。当前只建方法，不生成持仓或成交，不报告盈利。

## 可独立调用的程序

方法查询无第三方依赖。计算代码依赖 requirements.txt。工程验证使用 Python 3.12、NumPy 2.3、pandas 2.2、scikit-learn 1.8。只有未来决定开展计算时才需要在独立虚拟环境安装相容依赖。当前只需 plan.py 或直接查阅方法页。

| 入口 | 输入 | 返回 |
|---|---|---|
| plan.py pipeline | review、AH、AM、AC、hf、mf、阶段号、方案号、QF、roles、tracks、faults、角色全名或原编号 | 只读查双频交接、验收、六人协作与反馈 |
| plan.py monitor | hf、mf、YH、YM、YC、YK、YG、YX 或特征、标签、模型、生产、模拟、稳健性编号 | 只读查询监控、漂移、重训、迭代与淘汰判据 |
| plan.py production | hf、mf、ZH、ZM、ZV、ZC、ZK、ZG、ZX 或模拟、回测、组合和执行编号 | 只读查询生产方法、接口边界、核账、容错、授权和算例 |
| plan.py paper | hf、mf、WH、WM、WC、WK、WG、WX 或稳健性、回测、执行、组合编号 | 查询影子、模拟、漂移、差额、上线前判据及手算 |
| plan.py robust | hf、mf、RH、RM、RC、RK、RG、RX 或原时间窗、训练流程、回测、绩效、组合及执行编号 | 查询验证设计、统计公式、验收与反例 |
| plan.py backtest | hf、mf、BH、BM、BC、BK、BZ、BX 或上游决策、组合、执行编号 | 只读事件、绩效、归因、交易成本和诊断逻辑 |
| plan.py portfolio | hf、mf、PH、PM、PC、PS、PX 或决策、执行、场所编号 | 只读组合预算、风险限额、压力条件和算例 |
| plan.py execution | hf、mf、决策、相关标签、交易场所、EH、EM、EC、EX 或 EV 编号 | 只读撮合公式、市场规则、核对步骤及合成算例 |
| plan.py decision | hf、mf、决策编号、标签、模型、K、G 或 X 编号 | 只读公式、动作条件、市场约束和合成算例 |
| plan.py training | 频率、方案、目标、特征、模型、时间切分或 T1–T6 | 只读搭配、参数与验证设计 |
| plan.py label | 可选 hf、mf、方案号或标签号 | 只读定义与候选模型，不生成任何样本 |
| plan.py screen | 可选步骤或特征键 | 只查筛选验证方案与关联列 |
| screen.diagnose | 已同步的 X、y、列名、频率、封存边界与块长 | 仅在明确开展开发期验证时计算，按时间分折，输出复核表 |
| plan.py list / route / feature / model | 方案号、列名或卡片号 | 仅打印方法与依赖，无行情读写 |
| run.py list / catalog | 目录参数 | 模块列表，或仅用合成数据导出字典与模型卡 |
| run.py sample | hf 或 mf | 合成格式样例，不包含真实证券 |
| run.py check | 频率和原始表 | 数据合同检查及缺失摘要 |
| run.py features | 原始表，可指定列 | X.csv、dictionary.csv |
| run.py labels | 原始表、h，HF 可另选 δ | 单独的 y.csv，仅 LH01 或 LM01 |
| run.py audit | 原始表 | 覆盖、常数列、极端分位及至少 30 对观测的高相关列 |
| run.py train | 原始表、特征白名单、模型标识 | 仅在明确授权后运行，输出预测和分折诊断 |
| run.py study | 同上 | 组合调用特征、标签、审计和预测接口 |
| uncertainty.py | 未来的同步折外预测文件 | 条件区间，独立诊断 |

计算入口用 --mode hf 或 --mode mf、--input 源文件、--out 新目录。单独导出特征和审计默认 all。训练和组合入口默认 core，--features 允许显式单列或逗号分隔的列名。--models 支持 naive,linear,hist,extra 的非空子集。--horizon 默认 5 步，--folds 默认 3，--band-bp 默认 0。均是工程起点，无最优参数含义。保存输入和代码校验值，已有输出目录不覆盖。占位 spec 的方法只有研究说明，不能通过修改名字调用。不得把真实结果、密钥或数据放进全局配置与 Git。

纯方法校验可在隔离环境运行 `python3 -I -B -m unittest discover -s tests`。测试仅造数检查公式、字段、时点、接口和边界，不调用真实行情。维护时同步更新同一份字典和说明。包内这些新增脚本不注册新的全局角色、快捷方式或自动任务。
