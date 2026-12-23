import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from .market_input import parse
from .tools import compute
from .judge import evaluate,partial,required_action


class RealInput(unittest.TestCase):
    def test_evidence_not_error(self):
        rule=dict(id='sample',dimension='math',ref='M2',kind='math',gate=True)
        log=[dict(id=1,call={'tool':'math'},error='no data')]
        self.assertIsNone(evaluate([rule],{'1':[None,'missing',[1]]},log,set())['mean'])
        for score in [0,1]:
            with self.assertRaises(ValueError):
                evaluate([rule],{'1':[score,'bad',[1]]},log,set())
        other=dict(rule,id='other',kind='read',ref='F4')
        log.append(dict(id=2,call={'tool':'read'},result={'text':'stock'}))
        res=partial([rule,other],{'1':[0,'bad',[1]],'2':[1,'ok',[2]]},log,set())
        self.assertEqual(res['coverage'],.5)
        self.assertIsNone(res['mean'])
        self.assertEqual(res['failed_gates'],[])

    def test_action(self):
        i=dict(ref='V2',source_quote=['点击某日显示开收'])
        self.assertNotIn('hover',required_action(i))
        self.assertIn('click_xy',required_action(i))
        i.update(source_quote=['鼠标放上去看涨跌'])
        self.assertIn('hover',required_action(i))

    def test_table(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'quotes.csv'
            path.write_text('日期,开盘,最高,最低,收盘,成交量(手),前收\n'
                '2025-01-02,2,3,1,2,30,2\n2025-01-03,2,4,2,3,25,2\n')
            rows=parse(dict(query='示例000001近2个交易日'),path)
            self.assertEqual(compute(rows)['max_volume_shares']['volume'],'3000')
            self.assertEqual(compute(rows)['up_days_vs_declared_prev'],1)
            self.assertEqual(parse(dict(query='000001近3个交易日'),path),[])

    def test_window_endpoint(self):
        from .consistency import check
        row=dict(ref='M1',statement='按首末收盘价',score=1,evidence=[1,2],why='test')
        log=[dict(id=1,call={'tool':'answer'},result={}),
             dict(id=2,call={'tool':'math'},result={'return_pct':'-2.314'})]
        check([row],log,'窗前 -3%，首末 −2.31%')
        self.assertEqual(row['score'],1)
        check([row],log,'窗前 -3%')
        self.assertIsNone(row['score'])

    def test_outside(self):
        from .consistency import check
        row=dict(ref='V3',score=0,evidence=[1],why='no change')
        check([row],[dict(id=1,call={'tool':'drag','y':900},result={})],None)
        self.assertIsNone(row['score'])
