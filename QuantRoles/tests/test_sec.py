"""SEC pipeline contract. No network. All payloads are synthetic."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock


SPEC = importlib.util.spec_from_file_location('quant_sec', Path(__file__).resolve().parents[1] / 'tools/collect_sec.py')
sec = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sec)

CIK = '0000000011'
ACC = '0000000011-24-000001'


def mapping():
    return {'fields': ['ticker', 'cik', 'exchange', 'name'],
            'data': [['TEST-A', 11, 'X', '公司一'], ['TEST-B', 11, None, '公司一'], ['ALT', 22, 'Y', '公司二']]}


def filings():
    return {'cik': CIK, 'filings': {'recent': {'accessionNumber': [ACC], 'form': ['10-K'],
             'filingDate': ['2024-02-01'], 'acceptanceDateTime': ['2024-02-01T12:00:02-05:00']}}}


def fact(**kw):
    return dict({'start': '2023-01-01', 'end': '2023-12-31', 'filed': '2024-02-01',
                 'val': 94, 'accn': ACC, 'form': '10-K', 'fy': 2023, 'fp': 'FY'}, **kw)


def payload():
    return {'cik': 11, 'facts': {'us-gaap': {
        'Revenues': {'units': {'USD': [fact(), fact(), fact(accn='0000000011-24-000002',
                            filed='2024-03-04', form='10-K/A', val=95)]}},
        'GrossProfit': {'units': {'USD': [fact(val=53)]}},
        'NetIncomeLoss': {'units': {'USD': [fact(val=0)]}},
        'EarningsPerShareBasic': {'units': {'USD/shares': [fact(val=1.303)]}},
    }}}


def fake_fetch(url):
    if url == sec.TICKERS:
        doc = mapping()
    else:
        doc = payload() if 'companyfacts' in url else filings()
        if '0000000022' in url:
            doc['cik'] = 22
    return json.dumps(doc).encode()


class SecTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / 'SEC 记录'
        self.out, self.err = io.StringIO(), io.StringIO()
        for cm in (contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.err)):
            cm.__enter__()
            self.addCleanup(cm.__exit__, None, None, None)

    def read(self, key):
        return json.loads((self.folder / (key + '.json')).read_text(encoding='utf-8'))

    def test_multiple_ciks_dedup_and_manifest(self):
        f = mock.Mock(side_effect=fake_fetch)
        self.assertEqual(sec.collect(self.folder, ['TEST-A', 'test-b', '11', 'ALT'], f), 0)
        self.assertEqual(f.call_count, 5)
        man = self.read('manifest')
        self.assertEqual(len(man['feeds']), 7)
        for name, meta in man['feeds'].items():
            self.assertEqual(meta['status'], 'ok')
            self.assertEqual(meta['path'], name+'.json')
            self.assertTrue(meta['available_at'].endswith('+00:00'))
            self.assertEqual(hashlib.sha256((self.folder/meta['path']).read_bytes()).hexdigest(), meta['sha256'])
        self.assertIsNone(self.read('US_tickers')[1]['exchange'])
        facts = self.read('US_' + CIK + '_facts')
        self.assertEqual(len(facts), 5)
        self.assertEqual(facts[0]['accepted_at'], '2024-02-01T17:00:02+00:00')
        self.assertEqual(facts[0]['available_at'], man['feeds']['US_'+CIK+'_companyfacts']['available_at'])
        self.assertEqual(facts[0]['period'], 'annual')
        self.assertTrue(facts[1]['amendment'])
        self.assertIsNone(facts[1]['accepted_at'])
        self.assertEqual(facts[3]['value'], 0)
        self.assertTrue(facts[-1]['unit_ok'])
        with self.assertRaises(FileExistsError):
            sec.collect(self.folder, [], f)
        self.assertEqual(f.call_count, 5)

    def test_foreign_forms_conflict_period_and_missing(self):
        series = [fact(start=s, form='6-K') for s in (
            '2023-10-01', '2023-07-01', '2023-04-01', '2023-12-01')]
        doc = {'facts': {'ifrs-full': {
            'Revenue': {'units': {'GBP': series}},
            'DilutedEarningsLossPerShare': {'units': {'EUR': [fact(form='20-F'), fact(form='20-F', val=78)]}}
        }}}
        rows = sec.extract(doc, CIK, [], sec.now())
        self.assertEqual([r['period'] for r in rows[:4]], ['quarter','ytd_6m','ytd_9m','other'])
        self.assertTrue(all(r['conflict'] and not r['unit_ok'] for r in rows[-2:]))
        self.assertFalse(any(r['metric'] == 'gross_profit' for r in rows))
        self.assertIsNone(sec.accepted_utc('2024-02-01T12:00:02'))

    def test_ambiguous_ticker_and_failures(self):
        bad = mapping()
        bad['data'].append(['ALT', 33, 'OP', '公司三'])
        def fail(url):
            if url == sec.TICKERS:
                return json.dumps(bad).encode()
            return b'<blocked>' if 'submissions' in url else b'{"cik":11,"facts":{}}'
        self.assertEqual(sec.collect(self.folder, ['ALT', 'BAD', '11'], fail), 1)
        man = self.read('manifest')
        self.assertEqual(man['unresolved'], ['ALT', 'BAD'])
        for k in ('companyfacts','submissions'):
            entry = man['feeds']['US_'+CIK+'_'+k]
            self.assertEqual(entry['status'], 'unverified')
            self.assertIsNone(entry['path'])
            self.assertIsNone(entry['available_at'])
        self.assertFalse((self.folder / ('US_'+CIK+'_facts.json')).exists())

    def test_no_contact_or_permission(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(sec.request, 'build_opener') as opener:
            self.assertEqual(sec.main([]), 0)
            self.assertEqual(sec.main(['--list']), 0)
            for cmd in [['--network','--out',str(self.folder)],['--out',str(self.folder)]]:
                with self.assertRaises(SystemExit):
                    sec.main(cmd)
            opener.assert_not_called()
            self.assertFalse(self.folder.exists())

    def test_http_retry_blocks_redirects_and_redacts(self):
        # No real contact is ever passed to a live network stack.
        with mock.patch.object(sec.request,'build_opener') as op, mock.patch.object(sec.time,'sleep') as sleep:
            marker = 'test-only-secret'
            fetch = sec.network(marker)
            op.return_value.open.side_effect = [sec.error.HTTPError(sec.TICKERS, 429, marker,
                                                                     {'Retry-After': '17'}, None)
                                                for _ in range(3)]
            self.assertEqual(sec.collect(self.folder, ['11'], fetch), 1)
            self.assertEqual(op.return_value.open.call_count, 3)
            sleep.assert_any_call(17)
            sleep.assert_any_call(60)
            self.assertNotIn(marker, self.err.getvalue()+self.out.getvalue()+str(self.read('manifest')))
            with self.assertRaises(ValueError):
                sec.NoRedirect().redirect_request()

    def test_wrong_cik_and_short_columns(self):
        with self.assertRaises(ValueError):
            sec.companyfacts(payload(), '0000000003')
        bad = filings()
        bad['filings']['recent']['form'] = []
        with self.assertRaises(ValueError):
            sec.submissions(bad, CIK)
        with self.assertRaises(ValueError):
            sec.ticker_rows({'data': [], 'fields':['name', 'cik', 'ticker', 'exchange']})

    def test_http_success_to_cli(self):
        with mock.patch.object(sec.request,'build_opener') as op, mock.patch.object(sec.time,'sleep'), \
                mock.patch.object(sec,'contact',return_value='test-only-secret'):
            resp = op.return_value.open.return_value.__enter__.return_value
            resp.status = 200
            resp.geturl.return_value = sec.TICKERS
            resp.read.return_value = fake_fetch(sec.TICKERS)
            self.assertEqual(sec.main(['--network','--out',str(self.folder)]), 0)
            op.return_value.open.assert_called_once()
            self.assertNotIn('test-only-secret', str(self.read('manifest')))
            self.assertEqual(len(self.read('US_tickers')),3)


if __name__ == '__main__':
    unittest.main()
