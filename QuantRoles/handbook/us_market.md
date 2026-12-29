# 美股日线、开盘报价、逐笔成交和竞价结果

本工具只向 Alpaca 历史行情服务发送 GET 查询。只从已授权账户读取数据，遵守市场数据使用或再分发限制。不发订单、不读持仓、不购买订阅。以下代码用于接口演示，未作选股判断。

## 一次预览，一次采集

在安装包根目录运行。安装到项目后，脚本路径改成 `.outcome-quant/tools/collect_us_market.py`。需 Python 3.9+ 和系统 IANA 时区库。默认仅打印请求参数，不读取凭证、不发请求、不建立目录。

```bash
python3 -I -B tools/collect_us_market.py \
  --symbols AAPL,MSFT --benchmark SPY --start 2024-01-02 --end 2024-06-28 \
  --open-date 2024-06-28
```

确认授权后，在自己的 Mac 终端中通过已有的凭证管理方式提供 `APCA_API_KEY_ID` 和 `APCA_API_SECRET_KEY` 两个环境变量。不要把值发给 Agent、粘进脚本或放入项目目录。结果目录应在版本库之外，每次使用新名称。

```bash
python3 -I -B tools/collect_us_market.py --network \
  --symbols AAPL,MSFT --benchmark SPY --feed iex \
  --start 2024-01-02 --end 2024-06-28 --adjustment raw \
  --open-date 2024-06-28 --open-start 09:29 --open-end 09:35 \
  --out "$HOME/QuantData/us-iex-example-01"
```

- 仅取日线时去掉三个 `--open-` 参数。每批最多 100 个去重后的证券代码，含基准。默认基准 SPY 是 ETF，仅作代理，不能当成指数本身。替换为研究约定的可查询证券代码。
- IEX 仅覆盖单一交易场所。获准使用 SIP 后，将 `--feed iex` 换成 `--feed sip`，并改用新目录。若要获取日线区间内的开收盘竞价结果，额外加 `--auctions`，仅支持 SIP。不会自动切换数据源。
- 起止日期含首尾，结束日必须早于纽约当地今天。报价与逐笔成交只采样指定的一日，时间均为纽约当地时间，自动处理夏令时，起止瞬间均含。默认截止时刻为 09:35:00 整。若相邻窗口共用端点，合并时注意边界重复。不会自动补齐休市、停牌、延迟开盘等情况。
- 使用 `asof=-` 按当时代码直接查询，不自动拼接历史更名。标的池、上市状态和更名沿革要按研究时点另行核实。日线默认 `raw` 未复权。可按目标选择 `split`、`dividend`、`spin-off` 或 `all`。复权序列与未复权的开盘报价不可直接混比，未经核查的事后复权不能充当当时已知的输入。

## 快照和有效范围

| 文件 | 关键内容 | 使用边界 |
|---|---|---|
| `manifest.json` | 数据源、代码与基准、时区、起止、复权、每个文件的路径、参数、页数、记录数、缺失代码、校验值和 UTC 采集时间 | `available_at` 是本次本地采集时间。事件发生、市场首次可见及本机收到的时间应独立记录 |
| `bars.json` | `bars[证券代码]` 的升序数组。每行含 `t/o/h/l/c/v`，保留来源的 `n/vw` 等附加字段 | `t` 对应日线区间起点，当天完整收盘价和成交量在当日开盘时不可用 |
| `quotes.json` | `quotes[证券代码]`。时间 `t`、买卖价 `bp/ap`、买卖数量 `bs/as`、场所及条件码 | 仅最优价层级。数量单位须依该日数据字典确认，单边、零量、锁价与交叉报价需另查 |
| `trades.json` | `trades[证券代码]`。时间 `t`、价 `p`、量 `s`、交易所与条件码等来源字段 | 市场逐笔成交不证明自己的订单能在该价位成交 |
| `auctions.json` | `auctions[证券代码]` 中按 `d` 分日，`o`、`c` 为开盘和收盘竞价结果 | 按场所、条件、时戳核对，缺少数量记未知。同日可能有多个市场结果，不能直接拿第一笔当全市场官方开盘价 |

上述接口不提供完整委托簿、试撮价历史、订单级队列或本机历史接收时间。不要补造序号、深度或可用时间后送入 `opening.py`。开盘深度研究还需已授权且字段匹配的独立快照。

按 `next_page_token` 翻页，默认每页至多 10,000 条，按全部代码合计。每个端点默认至多 100 页。超过限制应先缩短时窗或分批。快照按来源事件时间保留纳秒字符串，同一时刻多条报价和成交均保留。

## 核验和故障

联网采集的退出码 0 表示本次端点均返回了所有请求代码的非空结果。仍须校验交易日覆盖、时段连续性、币种、条件码、公司行动和基准可比性。快照清单中 `files` 是记录列表，逐个核对 `path`、`sha256`、`status`。只有 `ok` 项才可当成已取回的候选输入。整批 `partial`、`failed`、`in_progress` 均不可宣称完成。未返回的记录按未知处理，不能填成零。

遇 401 检查本地环境变量，403 检查权限和数据覆盖，429 降低频率后换新目录重试。拒绝重定向且不会把错误正文、凭证或分页令牌写进清单。失败时保留已完成文件和状态，未完成的数据集需要重新采集。没有凭证时只能预览，无法验证账户权限。

## 接口依据

- [Alpaca 历史日线及复权参数](https://docs.alpaca.markets/us/reference/stockbars)
- [历史报价](https://docs.alpaca.markets/us/reference/stockquotes-1) 与 [历史成交](https://docs.alpaca.markets/us/reference/stocktrades-1)
- [历史集合竞价](https://docs.alpaca.markets/us/reference/stockauctions-1) 与 [单标的字段说明](https://docs.alpaca.markets/us/reference/stockauctionsingle-1)
- [认证、IEX 与 SIP 覆盖、日线聚合及历史代码映射](https://docs.alpaca.markets/us/docs/market-data-faq)
