"""Read one offline portfolio simulation. Python 3.9+, no network or file writes."""
import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime
from decimal import Decimal, DecimalException, localcontext
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def exact(obj, keys, where):
    require(isinstance(obj, dict) and set(obj) == set(keys.split()),
            f"{where} 字段缺失或多余，请对照示例")


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "JSON 含重复字段")
    return obj


def number(token):
    n = Decimal(token)
    require(n.is_finite() and abs(n) < 10 ** 18 and n.as_tuple().exponent >= -8,
            "数值只接受小于 10^18 的绝对值，最多 8 位小数")
    return n


def display(text, label):
    require(isinstance(text, str) and 0 < len(text.strip()) <= 1200 and
            len(text) <= 1200 and all(not unicodedata.category(c).startswith("C") and
                                     c not in "\u2028\u2029" for c in text),
            f"{label} 应是简短的非空单行文字")
    # Display supplied notes as plain text, never active Markdown or HTML.
    return re.sub(r"[!-/:-@\[-`{-~]", lambda m: f"&#{ord(m[0])};", text.strip())


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value),
            "编号须用简短的脱敏标识")
    return value


def timestamp(value):
    require(isinstance(value, str) and
            re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                         r"(?:[.][0-9]{1,6})?(?:Z|[+-](?:0[0-9]|1[0-9]|2[0-3]):[0-5][0-9])", value),
            "时间需包含年月日、时分秒和时区偏移")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("无效的日历日期或时间") from None


def amount(record, field):
    n = record[field]
    require(isinstance(n, Decimal), f"{field} 需要 JSON 数值")
    return n


def period(record):
    exact(record, "name currency basis start end opening closing", "组合或基准")
    require(record["basis"] == "total_return", "仅比较总回报口径")
    require(isinstance(record["currency"], str) and re.fullmatch("[A-Z]{3}", record["currency"]),
            "币种应为三位大写字母")
    start, end = timestamp(record["start"]), timestamp(record["end"])
    require(start < end, "起点须早于终点")
    opening, closing = amount(record, "opening"), amount(record, "closing")
    require(opening > 0 and closing >= 0, "期初须为正数，期末不能为负数")
    return (start, end, record["currency"]), (closing - opening) * 100 / opening


def parse_decision(d, end):
    exact(d, "decision_id instrument_id decision_at plan realized_pnl unrealized_change "
             "extra_costs observed action loss_reason process_violation prevention", "决策")
    key = identifier(d["decision_id"])
    asset = identifier(d["instrument_id"])
    when = timestamp(d["decision_at"])
    require(when <= end, f"{key} 决策时间晚于区间终点")
    fees = amount(d, "extra_costs")
    require(fees >= 0, f"{key} 额外税费不可为负")
    gross = amount(d, "realized_pnl") + amount(d, "unrealized_change")
    net = gross - fees
    plan = d["plan"]
    flags = []
    details = []
    if plan is None:
        flags.append("缺失事前记录")
    else:
        exact(plan, "captured_at why holding_period catalyst invalidation", "事前记录")
        require(timestamp(plan["captured_at"]) <= when, f"{key} 事前记录晚于决策")
        details.append(f'- 冻结于 {plan["captured_at"]}，模拟纳入依据为 {display(plan["why"], "why")}')
        details.append(f'- 预计持有 {display(plan["holding_period"], "holding_period")}。'
                       f'催化窗口为 {display(plan["catalyst"], "catalyst")}。'
                       f'失效条件为 {display(plan["invalidation"], "invalidation")}')
    violation = d["process_violation"]
    require(violation is None or type(violation) is bool, "违规状态须是 true、false 或 null")
    if violation is None:
        flags.append("纪律待核")
    elif violation:
        flags.append("违规但获利" if net > 0 else "流程违规")
    else:
        flags.append("未报违规")
    reason = d["loss_reason"]
    if reason is not None:
        reason = display(reason, "loss_reason")
    elif net < 0:
        flags.append("亏因待查")
    details.extend([f'- 实际进展与偏差为 {display(d["observed"], "observed")}',
                    f'- 模拟处理记录为 {display(d["action"], "action")}'])
    if net < 0:
        details.append(f'- 记录的亏损解释为 {reason or "待查"}')
    details.append(f'- 后续流程检查为 {display(d["prevention"], "prevention")}')
    return key, asset, gross, fees, net, "、".join(flags), details


def fmt(x):
    s = format(x, ",.8f")
    whole, frac = s.split(".")
    return whole + "." + frac.rstrip("0").ljust(2, "0")


def report(data):
    exact(data, "case_id review_id as_of mode external_flows portfolio benchmark decisions", "报告")
    require(data["mode"] == "offline_simulation" and data["external_flows"] is False,
            "仅接受声明为无外部资金流的离线模拟")
    case = identifier(data["case_id"])
    review = identifier(data["review_id"])
    p, b = data["portfolio"], data["benchmark"]
    span, rate = period(p)
    comparison, index_rate = period(b)
    require(span == comparison, "组合和基准的时段或币种不一致")
    require(span[1] <= timestamp(data["as_of"]), "复盘截点早于模拟期末")
    require(isinstance(data["decisions"], list), "decisions 应为数组")
    rows = [parse_decision(d, span[1]) for d in data["decisions"]]
    require(len({r[0] for r in rows}) == len(rows), "决策号重复，拒绝重复计算")
    rows.sort(key=lambda row: (row[4], row[0]))
    gross = sum((r[2] for r in rows), Decimal(0))
    fees = sum((r[3] for r in rows), Decimal(0))
    change = p["closing"] - p["opening"]
    gap = change - (gross - fees)
    diff = rate - index_rate
    direction = "领先" if diff > 0 else "落后" if diff < 0 else "持平"
    result = "未通过，逐笔归因暂不可采信" if gap else "金额相符，仍需复核数据及流程"
    lines = [
        "# 模拟组合复盘", "",
        f"**对账{result}。** 仅供离线研究，不构成投资建议。", "",
        f'研究编号 {case} · 复盘编号 {review} · 截点 {data["as_of"]}',
        f'区间 {p["start"]} 至 {p["end"]} · 币种 {p["currency"]} · 总回报口径', "",
        "| 对象 | 期初 | 期末 | 区间收益率 |", "|---|---:|---:|---:|",
        f'| 组合 {display(p["name"], "组合名")} | {fmt(p["opening"])} | {fmt(p["closing"])} | {rate:+.4f}% |',
        f'| 基准 {display(b["name"], "基准名")} | {fmt(b["opening"])} | {fmt(b["closing"])} | {index_rate:+.4f}% |',
        "", f"组合相对基准{direction}，净收益率差为 **{diff:+.4f} 个百分点**。只比较整体收益率。", "",
        f"按净值计算的净损益为 {fmt(change)}。逐决策毛损益合计 {fmt(gross)}，另扣税费 {fmt(fees)}，"
        f"净额合计 {fmt(gross - fees)}。净值变动减去逐项净额的差为 **{fmt(gap)}**。", "",
    ]
    if not rows:
        lines.append("没有决策记录，无法据此判定成交情况或达标。")
    else:
        for title, loss in [("亏损决策，按净损失绝对额从大到小", True), ("持平或获利决策，仍核查纪律", False)]:
            lines.extend(["## " + title, ""])
            group = [r for r in rows if (r[4] < 0) == loss]
            if not group:
                lines.extend(["无此类记录。", ""])
                continue
            lines.extend(["| 决策 | 脱敏标的 | 毛损益 | 另扣税费 | 净损益 | 记录状态 |",
                          "|---|---|---:|---:|---:|---|"])
            for key, asset, raw, cost, net, flags, _ in group:
                lines.append(f"| {key} | {asset} | {fmt(raw)} | {fmt(cost)} | {fmt(net)} | {flags} |")
            lines.append("")
        lines.extend(["## 决策核查", "", "下列原因和违规状态来自输入记录，尚未独立核实。", ""])
        for key, asset, _, _, _, flags, notes in rows:
            lines.extend([f"### {key} · {asset} · {flags}", "", *notes, ""])
    return "\n".join(lines), 2 if gap else 0


def main():
    parser = argparse.ArgumentParser(description="核对固定资金的离线模拟组合，输出 Markdown")
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        require(args.input.is_file() and not args.input.is_symlink(), "输入须为本地普通 JSON 文件")
        with args.input.open("rb") as stream:
            raw = stream.read(8 * 1024 * 1024 + 1)
        require(len(raw) <= 8 * 1024 * 1024, "文件超过 8 MiB")
        with localcontext() as ctx:
            ctx.prec = 72
            data = json.loads(raw.decode("utf-8-sig"), parse_int=number, parse_float=number,
                              parse_constant=number, object_pairs_hook=unique_object)
            text, code = report(data)
    except (ValueError, OSError, DecimalException, OverflowError, RecursionError) as error:
        print(f"输入无效，未生成报告。{error}", file=sys.stderr)
        return 1
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
