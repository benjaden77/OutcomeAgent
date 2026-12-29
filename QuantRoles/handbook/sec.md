# 美国公司披露与财务事实

## 首次采集

用 Python 3.9+，无额外依赖。在已安装项目根目录运行。直接使用解压包时，把命令里的 `.outcome-quant/tools/` 改为 `tools/`。先用 `--list` 检查来源，此步骤不联网。

```bash
python3 -I -B .outcome-quant/tools/collect_sec.py --list
```

[SEC 访问规范](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)要求标明访问方。使用 Mac 终端的下列子 Shell，提示出现后输入实际机构或个人的英文名称、一个空格和有效联系邮箱。由本人确定是否向 SEC 提供这一标识。输入时不显示字符。不要把内容发进对话，脚本不会将其记入清单。无需 SEC API 密钥。

```bash
(
  printf 'SEC User-Agent（英文名称 空格 联系邮箱）'
  IFS= read -rs SEC_USER_AGENT
  printf '\n'
  export SEC_USER_AGENT
  python3 -I -B .outcome-quant/tools/collect_sec.py --network \
    --out "$HOME/quant-data/sec-$(date -u +%Y%m%dT%H%M%SZ)" \
    --symbols AAPL MSFT
)
```

代码仅作接口示例。可将 `--symbols` 后的值换为 SEC ticker 或 CIK（1–10 位数字，含或不含 CIK 前缀）。同一 CIK 仅请求一次。省略整个 `--symbols AAPL MSFT` 参数时只取一次当前公司映射。相同证券代码出现于多个 CIK 时须改传 CIK。不要并发启动多个进程。大量研究应优先采用 [SEC 官方批量数据](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)及独立导入流程，本工具不自动循环下载全市场财务。

## 结果怎么用

每次使用新目录。进程返回 0 表示所请求的各项已落盘，1 表示有缺口，2 表示参数、联系信息或目录不可用。仅使用清单中状态为 `ok` 的文件，核对哈希和截止时点。403、本批 429 重试耗尽或服务器要求等待超过 120 秒时，停止后续联网。其他来源失败标记 `unverified`。每次请求前等待 1.2 秒。429 最多再试两次，至少等待 15 秒、60 秒并遵守更长的 Retry-After。拒绝跳转、非 200、空响应、异常结构和超过 96 MiB 的响应。批次中断必须重新核对预期公司和每个文件。

| 文件 | 口径与限制 |
| --- | --- |
| `manifest.json` | `feeds` 按文件主名索引。每项有 `url`、`requested_at`、`status`、`available_at`（UTC）、`path` 和 `sha256`。请求原文另有 `source_sha256`，派生表则列 `inputs`。`requested` 为已解析的 CIK 与输入代码，`unresolved` 仅在有未解析代码时出现。 |
| `US_tickers.json` | [证券映射](https://www.sec.gov/files/company_tickers_exchange.json)的当前行清单，含 `cik`、`ticker`、`name`、`exchange`。同公司可能有多个证券，交易所可缺失，含 OTC、ADR 和其他证券。SEC 不保证涵盖所有公司。历史选股需另有当期证券类型、上下市及代码变化记录。 |
| `US_{cik10}_submissions.json` | [近期披露](https://data.sec.gov/submissions/CIK0000320193.json)按行整理。包括 `accn`、`form`、`filingDate`、`reportDate`、`primaryDocument`、`items`、原始 `acceptanceDateTime` 和按显式时区转 UTC 的 `accepted_at`，无可靠时区时为 null。仅限 filings.recent，未下载更早附加索引、公告正文、电话会或附件。留意 10-K、10-Q、8-K，以及境外发行人的 20-F、40-F、6-K 等表单。 |
| `US_{cik10}_companyfacts.json` | [Company Facts](https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json)完整 JSON 对象重新序列化。SEC 汇总标准分类中面向整个申报实体的事实，自定义标签、部门数据可能缺失。 |
| `US_{cik10}_facts.json` | US GAAP 和 IFRS 的营收、毛利、净利润、基本及稀释 EPS 候选长表。名称为 `revenue`、`gross_profit`、`net_income`、`eps_basic`、`eps_diluted`。按 `taxonomy/tag/unit/start/end/accn/filed/form/value` 去重，保留修订、比较列、不同币种、同一指标不同标签。同条件数值冲突标 `conflict`，单位外形异常标 `unit_ok=false`。缺项无行，不填零。 |

文件名中的 `{cik10}` 替换为左侧补零的 10 位 CIK。金额沿用原币种及原始数值。EPS 单位由原标签指定，须核对拆股、ADR 换股比和复权。财年与财季标签可能描述申报期而非比较期间。先用 `start/end` 核对起止日期。含首尾天数约 80–100 天归为 `quarter`，170–196 天为 `ytd_6m`，255–290 天为 `ytd_9m`，350–380 天为 `annual`，其余为 `other`。这些是研究筛选区间，6 个月或 9 个月也可能是过渡期间，须核实财年起点。不要将累计数当单季、季报当月报、不同收入标签直接加总或用累计 EPS 相减。不自动将亏损公司的利润率补成零。

## 历史时点

`filed` 是日期，`accepted_at` 是披露被接收的时间。SEC 的[访问说明](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)指出，部分申报会下一工作日才传播，另有纠正和撤回。采集后的 `available_at` 是本机可见时间。派生行记录其上游最晚可用时刻，使用时同时核对派生文件清单的落盘时刻。只有归档快照及相关资料都早于决策截止时点，才能作为当时的证据。今天抓到的旧财报不能证明历史回测当日就已看到该版本。不同版本按披露编号分别留档，可疑修订交给人工核对。

下一步见同目录的 `us_panel.md`。数据只用于研究，无实时行情、开盘订单簿、公司预测或交易接口。
