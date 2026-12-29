"""Read one local JSONL snapshot stream, reconstruct as-of observability only."""
import argparse
from datetime import datetime
from decimal import Decimal, DecimalException
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


PHASES = {"indicative": "盘前试撮", "opening": "实际开盘", "continuous": "连续盘"}
FIELDS = set("market venue instrument_id session seq phase event_at available_at bids asks".split())


def check(ok, message):
    if not ok:
        raise ValueError(message)


def object_no_dups(pairs):
    value = dict(pairs)
    check(len(value) == len(pairs), "重复字段")
    return value


def stamp(value):
    check(isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:[.][0-9]{1,6})?(?:Z|[+-](?:0[0-9]|1[0-9]|2[0-3]):[0-5][0-9])", value),
        "须提供带时区的年月日时分秒，最多六位小数")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("日期或时间无效") from None


def price(value):
    check(type(value) in (Decimal, int), "价格须为数值")
    n = Decimal(value)
    check(n.is_finite() and 0 < n < 10**15 and n.as_tuple().exponent >= -10,
          "价格须为正且最多十位小数")
    return n


def counter(n):
    check(type(n) is int and 0 <= n < 2**63, "序号或股数须为非负整数")
    return n


def book(array, bid):
    check(isinstance(array, list), "盘口须为列表")
    previous = None
    for pair in array:
        check(isinstance(pair, list) and len(pair) == 2, "每档须为价格和股数")
        level = price(pair[0])
        counter(pair[1])
        check(previous is None or (level < previous if bid else level > previous),
              "价格重复或非最优档在前")
        previous = level


def verify(row):
    check(isinstance(row, dict) and row.get("phase") in tuple(PHASES), "缺少或未知的交易阶段")
    expected = FIELDS | ({"open_price", "open_shares"} if row["phase"] == "opening" else set())
    check(set(row) == expected, "字段缺失或多余，请对照示例")
    check(row["market"] in ("TW", "US"), "市场须为 TW 或 US")
    for key in ("venue", "instrument_id"):
        check(isinstance(row[key], str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", row[key]),
              "需要脱敏的场所及标的代码")
    when, seen = stamp(row["event_at"]), stamp(row["available_at"])
    check(when <= seen, "可用时间早于行情事件")
    local = ZoneInfo("Asia/Taipei" if row["market"] == "TW" else "America/New_York")
    check(row["session"] == when.astimezone(local).date().isoformat(), "事件与市场交易日不一致")
    counter(row["seq"])
    if row["phase"] == "opening":
        price(row["open_price"])
        check(counter(row["open_shares"]) > 0, "实际开盘股数须大于零")
    book(row["bids"], True)
    book(row["asks"], False)
    return when, seen


def quote(row, depth):
    buys, sells = row["bids"], row["asks"]
    def best(side):
        return f"{side[0][0]} × {side[0][1]}" if side and side[0][1] else "未知"
    label = (f'行情 {row["event_at"]}，可用 {row["available_at"]}。'
             f"买一 {best(buys)}，卖一 {best(sells)}，买 {len(buys)} 档、卖 {len(sells)} 档。")
    if min(len(buys), len(sells)) < depth:
        return label + " 深度不足，不平衡未知。"
    top = (buys[:depth], sells[:depth])
    b, s = [sum(q for _, q in side) for side in top]
    if not b + s or any(q == 0 for side in top for _, q in side):
        return label + " 前档存在零量或分母为零，不平衡未知。"
    if row["phase"] == "continuous" and buys[0][0] >= sells[0][0]:
        return label + " 连续盘锁价或交叉，需复核，不平衡未知。"
    return label + f" 前 {depth} 档买 {b} 股、卖 {s} 股，不平衡 {Decimal(b-s)/(b+s):+.2%}。"


def summary(path, cutoff, depth):
    check(path.is_file() and not path.is_symlink(), "请提供普通本地文件")
    check(1 <= depth <= 10000, "深度须在 1 至 10000 之间")
    latest = {}
    visible = late = future = gaps = 0
    identity = previous = last_visible = None
    with path.open("rb") as source:
        for line, raw in enumerate(source, 1):
            try:
                check(0 < len(raw) <= 2**20, "一行最多 1 MiB")
                row = json.loads(raw.decode("utf-8"), object_pairs_hook=object_no_dups, parse_float=Decimal)
                when, seen = verify(row)
                current = tuple(row[k] for k in ("market", "venue", "instrument_id", "session"))
                check(identity is None or current == identity, "不可混合市场、场所、标的或交易日")
                identity = current
                seq = row["seq"]
                check(previous is None or previous < seq, "序号须严格递增，不可重复")
                previous = seq
                if seen > cutoff:
                    if when > cutoff:
                        future += 1
                    else:
                        late += 1
                    continue
                if last_visible is not None and seq > last_visible + 1:
                    gaps += 1
                last_visible = seq
                visible += 1
                phase = row["phase"]
                check(phase != "opening" or phase not in latest, "多个可见开盘成交记录，请先核实版本")
                if phase not in latest or (when, seq) > latest[phase][:2]:
                    latest[phase] = (when, seq, row)
            except (ValueError, OverflowError, DecimalException, RecursionError) as exc:
                raise ValueError(f"第 {line} 行无效。{exc}") from None
    check(identity is not None, "文件为空")
    print("# 开盘快照核查\n")
    print(f'{" / ".join(identity)} · 截点 {cutoff.isoformat()} · 前 {depth} 档\n')
    print(f"可见 {visible} 行，排除 {late+future} 行（未来事件 {future} 行，截点前发生但尚未可用 {late} 行）。")
    print(f"可见序号有 {gaps} 处跳号。跳号可能源于延迟或缺样，连续也不证明数据完整。")
    for phase, title in PHASES.items():
        print(f"\n## {title}\n")
        if phase not in latest:
            print(f"{title}未知，截点内未见记录。")
            continue
        row = latest[phase][2]
        if phase == "opening":
            print(f'实际开盘价 {row["open_price"]}，成交 {row["open_shares"]} 股。')
        print(quote(row, depth))
    print("\n仅描述已可见快照。五档不能还原订单队列、个别成交概率或自身成交。")


def main():
    parser = argparse.ArgumentParser(description="离线核查单一交易日的开盘快照")
    parser.add_argument("input", type=Path)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--depth", type=int, default=5)
    args = parser.parse_args()
    try:
        summary(args.input, stamp(args.as_of), args.depth)
    except ZoneInfoNotFoundError:
        print("本机缺少 IANA 时区数据库，无法核对交易日。", file=sys.stderr)
        return 1
    except (ValueError, OSError, OverflowError, DecimalException) as error:
        print(f"输入无效。{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
