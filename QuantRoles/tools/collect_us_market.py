"""Read-only historical US equities data. No network unless --network is present."""
import argparse
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
from time import sleep
from urllib import error, parse, request
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


BASE = "https://data.alpaca.markets/v2/stocks/"
EASTERN = "America/New_York"
UTC = timezone.utc
PAGE_BYTES = 16 * 1024 * 1024
ENDPOINTS = ("bars", "quotes", "trades", "auctions")
CREDENTIALS = ("APCA_API_KEY_ID", "APCA_API_SECRET_KEY")


class Problem(Exception):
    """Only constant, public diagnostics belong here."""


def check(condition, cause):
    if not condition:
        raise Problem(cause)


def now():
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def stamp(dt):
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def clock(value):
    check(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?", value), "请使用纽约时间 HH:MM 或 HH:MM:SS")
    return time.fromisoformat(value)


def plan(a):
    zone = ZoneInfo(EASTERN)
    start, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
    check(start <= end < datetime.now(zone).date(), "起始日不得晚于结束日，结束日须早于纽约当地今天")
    syms = [s.strip().upper() for s in a.symbols.split(",")]
    benchmark = a.benchmark.strip().upper()
    syms = list(dict.fromkeys(syms + [benchmark]))
    check(1 <= len(syms) <= 100 and all(re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", s) for s in syms),
          "请输入英文股票代码，以逗号分隔，每批连同基准最多 100 个")
    check(1 <= a.page_size <= 10000 and 1 <= a.max_pages <= 1000, "分页大小须为 1–10000，页数上限须为 1–1000")
    check(not a.auctions or a.feed == "sip", "历史竞价结果仅支持已授权的 --feed sip")
    check(a.open_date or not (a.open_start or a.open_end), "指定开盘时段前须设置 --open-date")
    day_start = stamp(datetime.combine(start, time(), zone))
    midnight = datetime.combine(end + timedelta(days=1), time(), zone)
    day_end = stamp(midnight - timedelta(seconds=1))[:-1] + ".999999999Z"
    common = dict(symbols=",".join(syms), feed=a.feed, sort="asc", currency="USD",
                  limit=a.page_size, asof="-", start=day_start, end=day_end)
    parts = {"bars": dict(common, timeframe="1Day", adjustment=a.adjustment)}
    if a.open_date:
        day = date.fromisoformat(a.open_date)
        check(start <= day <= end, "开盘日期须在日线范围内")
        left, right = clock(a.open_start or "09:29"), clock(a.open_end or "09:35")
        check(time(4) <= left < right <= time(20), "开盘采样须使用纽约同一日 04:00 至 20:00 之间的升序时间")
        for name in ("quotes", "trades"):
            parts[name] = dict(common, start=stamp(datetime.combine(day, left, zone)),
                                end=stamp(datetime.combine(day, right, zone)))
    if a.auctions:
        parts["auctions"] = common
    return dict(schema=1, provider="alpaca", status="planned", timezone=EASTERN, symbols=syms,
                benchmark=benchmark, feed=a.feed, adjustment=a.adjustment, start=a.start, end=a.end,
                open_date=a.open_date, max_pages=a.max_pages,
                files=[dict(path=k + ".json", dataset=k, url=BASE+k, parameters=v,
                            status="pending") for k, v in parts.items()])


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise Problem("拒绝重定向")


def transport():
    keys = [os.environ.get(k, "") for k in CREDENTIALS]
    check(all(re.fullmatch(r"[!-~]+", v) for v in keys), "缺少有效的 APCA_API_KEY_ID 或 APCA_API_SECRET_KEY 环境变量")
    headers = {k.replace("_", "-"): v for k, v in zip(CREDENTIALS, keys)}
    headers["Accept"] = "application/json"
    opener = request.build_opener(request.ProxyHandler({}), NoRedirect())

    def fetch(kind, params):
        check(kind in ENDPOINTS, "非允许的数据集")
        url = BASE + kind + "?" + parse.urlencode(params)
        req = request.Request(url, method="GET", headers=headers)
        try:
            with opener.open(req, timeout=30) as resp:
                check(resp.status == 200 and resp.geturl() == url, "响应地址或状态异常")
                raw = resp.read(PAGE_BYTES + 1)
        except error.HTTPError as exc:
            exc.close()
            raise Problem("HTTP %d" % exc.code) from None
        check(len(raw) <= PAGE_BYTES, "单页过大，请减少 --page-size")
        check(not any(k.encode() in raw for k in keys), "响应包含敏感字段，已拒收")
        return json.loads(raw)
    return fetch


def timestamp(value):
    # Never round the source nanoseconds when ordering or storing ticks.
    if not isinstance(value, str):
        raise Problem("缺少市场时间")
    match = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(Z|[+-]\d\d:\d\d)", value)
    check(match, "时间戳须符合 RFC 3339 且含时区")
    sec, sub, tz = match.groups()
    dt = datetime.fromisoformat(sec + ("+00:00" if tz == "Z" else tz))
    return dt.astimezone(UTC), (sub or "").ljust(9, "0")


def numeric(row, names):
    for k in names:
        v = row.get(k)
        check(type(v) in (int, float) and math.isfinite(v) and v >= 0, "行情数值缺失或非法")


def validate(kind, row, bounds, day_bounds):
    check(isinstance(row, dict), "数据行格式非法")
    if kind == "auctions":
        day = date.fromisoformat(row["d"])
        check(day_bounds[0] <= day <= day_bounds[1], "竞价日期不在查询区间")
        for key in ("o", "c"):
            check(isinstance(row[key], list), "竞价分组结构不符")
            for item in row[key]:
                numeric(item, ["p"])
                check(bounds[0] <= timestamp(item["t"]) <= bounds[1], "竞价时间不在查询区间")
        return day
    t = timestamp(row["t"])
    check(bounds[0] <= t <= bounds[1], "行情时间不在查询区间")
    if kind == "bars":
        numeric(row, ["o", "h", "l", "c", "v"])
        check(row["l"] <= min(row["o"], row["c"]) <= max(row["o"], row["c"]) <= row["h"]
              and row["l"] > 0, "日线价格不一致")
        return t[0].astimezone(ZoneInfo(EASTERN)).date()
    numeric(row, ["bp", "bs", "ap", "as"] if kind == "quotes" else ["p", "s"])
    return t


def collect_part(item, info, folder, fetch, pause):
    kind = item["dataset"]
    params = item["parameters"].copy()
    bounds = timestamp(params["start"]), timestamp(params["end"])
    day_bounds = date.fromisoformat(info["start"]), date.fromisoformat(info["end"])
    counts = dict.fromkeys(info["symbols"], 0)
    seen = set()
    current = last = None
    digest = hashlib.sha256()
    tmp = folder / (kind + ".part")
    item.update(requested_at=now(), pages=0)
    with tmp.open("xb") as out:
        def write(data):
            digest.update(data)
            out.write(data)
        write(b'{"' + kind.encode() + b'":{')
        while True:
            if item["pages"]:
                sleep(pause)
            page = fetch(kind, params.copy())
            check(isinstance(page, dict) and isinstance(page.get(kind), dict) and "next_page_token" in page,
                  "响应结构不符或缺少分页字段")
            check(page.get("currency", "USD") == "USD", "非预期币种")
            item["pages"] += 1
            # API pages are symbol-major. Stream one symbol at a time, including
            # when a symbol continues over multiple pages; memory is page-bounded.
            for sym, rows in sorted(page[kind].items()):
                check(sym in counts and isinstance(rows, list), "响应标的或行结构不符")
                if not rows:
                    continue
                if current != sym:
                    check(not counts[sym], "跨页顺序异常")
                    if current:
                        write(b"],")
                    current, last = sym, None
                    write(json.dumps(sym).encode() + b":[")
                for row in rows:
                    moment = validate(kind, row, bounds, day_bounds)
                    check(last is None or moment >= last, "同一代码的数据时间倒序")
                    if kind in ("bars", "auctions"):
                        check(moment != last, "同一代码的日记录重复")
                    last = moment
                    if counts[sym]:
                        write(b",")
                    write(json.dumps(row, allow_nan=False, separators=(",", ":")).encode())
                    counts[sym] += 1
            token = page["next_page_token"]
            if token is None:
                break
            check(isinstance(token, str) and 0 < len(token) < 8192 and token not in seen, "分页标识无效或循环")
            check(item["pages"] < info["max_pages"], "达到分页上限，请缩短区间或分批")
            seen.add(token)
            params["page_token"] = token
        if current:
            write(b"]")
        write(b"}}\n")
    tmp.replace(folder / item["path"])
    missing = [key for key, n in counts.items() if not n]
    status = ("partial" if current else "empty") if missing else "ok"
    item.update(status=status, available_at=now(), sha256=digest.hexdigest(), rows=sum(counts.values()),
                by_symbol=counts, missing_symbols=missing)


def save(folder, info):
    work = folder / "manifest.part"
    with work.open("x", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
        f.write("\n")
    work.replace(folder / "manifest.json")


def collect(info, folder, fetch, pause=0.4):
    folder = Path(folder).expanduser()
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    info.update(status="in_progress", started_at=now())
    save(folder, info)
    for i, item in enumerate(info["files"]):
        if i:
            sleep(pause)
        try:
            collect_part(item, info, folder, fetch, pause)
        except Exception as exc:
            # Server bodies, URLs, headers, tokens and arbitrary exception text are private.
            message = str(exc) if isinstance(exc, Problem) else "传输、文件或数据校验失败"
            item.update(status="error", reason=message, failed_at=now())
            (folder / (item["dataset"] + ".part")).unlink(missing_ok=True)
            print(item["dataset"], message, file=sys.stderr)
            break
        print(item["dataset"], item["status"], item["rows"], "rows")
        save(folder, info)
    complete = all(item["status"] == "ok" for item in info["files"])
    has_rows = any(item.get("rows", 0) for item in info["files"])
    info.update(status="ok" if complete else ("partial" if has_rows else "failed"), available_at=now())
    save(folder, info)
    return 0 if complete else 1


def main(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False, description="美股历史行情。默认仅预览，显式 --network 才访问 Alpaca 行情。")
    p.add_argument("--symbols", required=True, help="逗号分隔的候选代码")
    p.add_argument("--benchmark", default="SPY", help="基准证券代码，默认 SPY")
    p.add_argument("--start", required=True, help="纽约起始日期 YYYY-MM-DD")
    p.add_argument("--end", required=True, help="纽约结束日期 YYYY-MM-DD，须为历史日期")
    p.add_argument("--out", type=Path, help="新的快照目录")
    p.add_argument("--feed", choices=["iex", "sip"], default="iex")
    p.add_argument("--adjustment", choices=["raw", "split", "dividend", "spin-off", "all"], default="raw")
    p.add_argument("--open-date", help="额外下载该日的报价、逐笔成交")
    p.add_argument("--open-start", help="纽约当地起始时间，默认 09:29")
    p.add_argument("--open-end", help="纽约当地结束时间，默认 09:35")
    p.add_argument("--auctions", action="store_true", help="加采历史竞价，仅 SIP")
    p.add_argument("--page-size", type=int, default=10000)
    p.add_argument("--max-pages", type=int, default=100, help="每端点的最大页数")
    p.add_argument("--network", action="store_true", help="确认允许联网采集")
    a = p.parse_args(argv)
    try:
        info = plan(a)
        if not a.network:
            print(json.dumps(info, ensure_ascii=False, indent=2))
            return 0
        check(a.out is not None, "联网前请指定 --out 新目录")
        check(not a.out.expanduser().exists() and not a.out.expanduser().is_symlink(), "输出目录已存在，请更换目录")
        return collect(info, a.out, transport())
    except Problem as exc:
        print(str(exc), file=sys.stderr)
    except ZoneInfoNotFoundError:
        print("缺少 America/New_York 时区数据，请检查系统时区库", file=sys.stderr)
    except (ValueError, OverflowError):
        print("请检查日期与时间参数", file=sys.stderr)
    except (OSError, RuntimeError):
        print("无法建立快照或写入清单，请检查环境及目录", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
