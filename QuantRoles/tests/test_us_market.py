"""All requests use fixtures. No tokens, user accounts or live endpoints."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from urllib import error, parse


spec = importlib.util.spec_from_file_location("us_market_fixture", Path(__file__).resolve().parents[1] / "tools/collect_us_market.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
SAMPLE = {"t": "2024-01-02T05:00:00Z", "o": 2, "h": 4, "l": 1, "c": 3, "v": 22, "n": 8, "vw": 2.4}
STAMP = "2024-01-02T14:30:00.123456789Z"
SYMBOLS = ["AA", "BB", "SPY"]
BASE = ["--start", "2024-01-02", "--end", "2024-07-03", "--symbols", "aa,BB,AA"]
KEY = "fake-key-name-only"
SECRET = "fake-test-secret-no-network"


def fixture(kind, params):
    data = {"bars": SAMPLE, "quotes": {"t": STAMP, "bp": 2, "bs": 3, "ap": 4, "as": 6},
            "trades": {"t": STAMP, "p": 3, "s": 8},
            "auctions": {"d": "2024-01-02",
                         "o": [{"p": 2, "x": "N", "c": "O", "t": STAMP}],
                         "c": [{"p": 3, "x": "N", "c": "M", "t": "2024-01-02T21:00:00Z"}]}}
    return {kind: {s: [data[kind]] for s in SYMBOLS}, "next_page_token": None}


class USMarket(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.folder = Path(t.name) / "新快照"
        self.network = [*BASE, "--out", str(self.folder), "--network"]

    def runmain(self, args):
        self.log = io.StringIO()
        with contextlib.redirect_stdout(self.log), contextlib.redirect_stderr(self.log):
            return m.main(args)

    def preview(self, *extra):
        self.assertEqual(self.runmain([*BASE, *extra]), 0)
        return json.loads(self.log.getvalue())

    def read(self, name="manifest"):
        return json.loads((self.folder / (name + ".json")).read_bytes())

    def collect(self, fetch, *extra):
        plan = self.preview(*extra)
        self.log = io.StringIO()
        with contextlib.redirect_stdout(self.log), contextlib.redirect_stderr(self.log):
            return m.collect(plan, self.folder, fetch, pause=0)

    def test_preview_is_offline_and_ny_dst_correct(self):
        with mock.patch.object(m, "transport", side_effect=AssertionError):
            info = self.preview("--open-date", "2024-07-03", "--out", str(self.folder))
        self.assertFalse(self.folder.exists())
        self.assertEqual(info["symbols"], SYMBOLS)
        self.assertEqual(info["feed"], "iex")
        bars, quotes, trades = [item["parameters"] for item in info["files"]]
        self.assertEqual(bars["start"], "2024-01-02T05:00:00Z")
        self.assertEqual(bars["end"], "2024-07-04T03:59:59.999999999Z")
        self.assertEqual(quotes["start"], "2024-07-03T13:29:00Z")
        self.assertEqual(quotes, trades)
        self.assertNotIn("adjustment", quotes)
        self.assertEqual(bars["adjustment"], "raw")
        self.assertEqual(bars["timeframe"], "1Day")

    def test_sip_all_datasets(self):
        self.assertEqual(self.collect(fixture, "--open-date", "2024-01-02", "--feed", "sip",
                                      "--auctions", "--adjustment", "all"), 0)
        info = self.read()
        self.assertEqual(info["status"], "ok")
        self.assertTrue(info["available_at"].endswith("Z"))
        self.assertEqual(info["feed"], "sip")
        self.assertEqual(info["adjustment"], "all")
        self.assertEqual(self.read("quotes")["quotes"]["BB"][0]["t"], STAMP)
        self.assertEqual(self.read("auctions")["auctions"]["SPY"][0]["d"], "2024-01-02")
        self.assertEqual([i["dataset"] for i in info["files"]], list(m.ENDPOINTS))
        for item in info["files"]:
            self.assertEqual(hashlib.sha256((self.folder / item["path"]).read_bytes()).hexdigest(),
                             item["sha256"])
            self.assertEqual(item["by_symbol"]["SPY"], 1)
            self.assertTrue(item["available_at"].endswith("Z"))

    def test_follow_short_page_and_continue_a_symbol(self):
        def page(kind, params):
            if "page_token" not in params:
                return {"bars": {"AA": [SAMPLE]}, "next_page_token": "unpublished"}
            self.assertEqual(params["page_token"], "unpublished")
            more = fixture(kind, params)
            more["bars"]["AA"] = [dict(SAMPLE, t="2024-01-03T05:00:00Z")]
            return more
        self.assertEqual(self.collect(page), 0)
        self.assertEqual(len(self.read("bars")["bars"]["AA"]), 2)
        self.assertEqual(self.read()["files"][0]["pages"], 2)
        self.assertNotIn("unpublished", str(self.read()))

    def test_no_permissions_or_bad_options_no_folder(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            for extra in [[], ["--end", "2023-12-12"], ["--open-date", "2024-12-31"],
                          ["--open-start", "09:30"], ["--auctions"], ["--symbols", "AAPL&feed=sip"],
                          ["--open-date", "2024-01-02", "--open-start", "01:30"]]:
                self.assertEqual(self.runmain([*self.network, *extra]), 1)
                self.assertFalse(self.folder.exists())

    def test_missing_symbol_is_partial(self):
        def incomplete(kind, params):
            page = fixture(kind, params)
            del page[kind]["SPY"]
            return page
        self.assertEqual(self.collect(incomplete), 1)
        self.assertEqual(self.read()["status"], "partial")
        self.assertEqual(self.read()["files"][0]["missing_symbols"], ["SPY"])

    def test_bad_value_never_trusted(self):
        def malformed(kind, params):
            return {"bars": {"AA": [dict(SAMPLE, c=float("nan"))]}, "next_page_token": None}
        self.assertEqual(self.collect(malformed), 1)
        self.assertFalse((self.folder / "bars.json").exists())
        self.assertEqual(self.read()["status"], "failed")

    def test_pagination_cycle_and_partial_cleanup(self):
        self.assertEqual(self.collect(lambda *_: {"bars": {}, "next_page_token": "excess"}), 1)
        self.assertEqual(self.read()["files"][0]["pages"], 2)
        self.assertNotIn("excess", str(self.read()))
        self.assertFalse((self.folder / "bars.part").exists())

    def test_no_replacing_existing_snapshot(self):
        self.assertEqual(self.collect(fixture), 0)
        before = self.read()
        self.assertEqual(self.runmain(self.network), 1)
        self.assertEqual(before, self.read())

    def test_reject_http_redirects(self):
        with self.assertRaises(m.Problem):
            m.NoRedirect().redirect_request(None, None, 302, "ignored", {}, "https://example.invalid/")

    def test_private_transport_and_safe_error(self):
        with mock.patch.dict(os.environ, dict(zip(m.CREDENTIALS, [KEY, SECRET])), clear=True), \
                mock.patch.object(m.request, "build_opener") as op:
            op.return_value.open.side_effect = error.HTTPError("https://example.invalid/", 403, SECRET,
                                                               {}, io.BytesIO(KEY.encode()))
            self.assertEqual(self.runmain(self.network), 1)
            req = op.return_value.open.call_args.args[0]
            self.assertEqual(req.get_method(), "GET")
            self.assertEqual(req.full_url.split("?")[0], "https://data.alpaca.markets/v2/stocks/bars")
            query = parse.parse_qs(parse.urlsplit(req.full_url).query)
            self.assertEqual(query["symbols"], ["AA,BB,SPY"])
            self.assertEqual(query["asof"], ["-"])
            self.assertIn(("Apca-api-key-id", KEY), req.header_items())
            self.assertIn(("Apca-api-secret-key", SECRET), req.header_items())
            self.assertIn("403", self.log.getvalue())
            for value in [KEY, SECRET]:
                self.assertNotIn(value, str(self.read()) + req.full_url + self.log.getvalue())

    def test_exception_text_never_echoed(self):
        def fail(*_):
            raise RuntimeError(SECRET)
        self.assertEqual(self.collect(fail), 1)
        self.assertNotIn(SECRET, self.log.getvalue() + str(self.read()))


if __name__ == "__main__":
    unittest.main()
