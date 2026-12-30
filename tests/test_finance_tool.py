import json, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from kline.scoring.finance_tool import audit,calculate,extract,tool,repo_days
from kline.scoring.formal_reward import adjudicate
from tests.test_formal_reward import base

class FinancialTests(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(date=f'2024-04-{i+1:02}',open=x,high=x+1,low=x-1,close=x,volume=100+i)
                   for i,x in enumerate([20,30,24,18,24,36])]
        self.src='const daily='+json.dumps(self.rows)
    def test_general_tool(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'a.html'
            p.write_text(self.src)
            self.assertEqual(tool(p,dict(op='ma',window=3))['calculation']['value'],26)
            self.assertEqual(tool(p,dict(op='drawdown'))['calculation']['percent'],-40)
            self.assertEqual(tool(p,dict(op='summary',field='volume',last=3))['calculation']['mean'],104)
            self.assertEqual(tool(p,dict(op='return',start='2024-04-04'))['calculation']['percent'],100)
            self.assertIn('error',tool(p,dict(op='ma',window=7)))
            self.assertIn('error',tool(p,dict(op='eval')))
            self.assertIn('error',tool(p,dict(op='return',last=-1)))
    def test_curve_and_incomplete_window(self):
        self.rows[-2]['m3']=99
        self.rows[-1]['m3']=26
        s='const candles='+json.dumps(self.rows).replace('"m3":','m3:')
        d=audit(s,'蜡烛图','MA3')
        self.assertEqual(d['findings'][0]['level'],'S1')
        self.assertEqual(len(d['checks'][0]['mismatches']),1)
        self.assertFalse(audit(self.src,'MA7','最新MA7为12.33')['findings'])
    def test_precision_and_multi_window(self):
        self.assertFalse(audit(self.src,'MA3','最新MA3为26.00 近6日最大回撤40%')['findings'])
        self.assertFalse(audit(self.src,'MA3','半年最大回撤12%')['findings'])
        self.assertEqual(len(audit(self.src,'MA3','最新MA3为25.98 近6日最大回撤10%')['findings']),2)
        self.assertFalse(audit(self.src+';const alt='+json.dumps(self.rows[1:]),'MA3','最新MA3为99.99')['findings'])
    def test_numeric_boundary(self):
        for sep in (' ', '\n', '\t'):
            visible='最后一天 MA3'+sep+'26.00'+sep+'2025-10-23'
            result=audit(self.src,'MA3',visible)
            self.assertFalse(result['findings'])
            self.assertEqual(result['checks'][0]['compared'][0][1],'26.00')
            self.assertTrue(audit(self.src,'MA3',visible.replace('26.00','25.98'))['findings'])

    def test_exponential_is_not_simple(self):
        source='const daily='+json.dumps([dict(r,ma3=20) for r in self.rows])
        self.assertTrue(audit(source,'MA3','简单均线')['findings'])
        self.assertFalse(audit(source,'MA3','均线为EMA（3）')['findings'])
        self.assertFalse(audit(source,'MA3','采用wma3')['findings'])

    def test_settlement(self):
        self.assertEqual([repo_days(d) for d in range(5)],[1,1,1,3,1])
        self.assertFalse(audit('','逆回购','周四做1天期GC001计息3天')['findings'])
        self.assertFalse(audit('','逆回购','节前周五做1天期GC001计息3天')['findings'])
        self.assertEqual(audit('','逆回购','周二做1天期GC001计息3天')['findings'][0]['level'],'S0')
    def test_direct_binding(self):
        b=base()
        b['objectiveTerms']=['正确算出近6日最大回撤']
        r=adjudicate(b,dict(audit(self.src,'','近6日最大回撤10%'),coverage={}))
        self.assertEqual(r['objective'][0][0],0)
        self.assertEqual(r['score'],.5)
    def test_unsupported(self):
        self.assertFalse(extract('var x = [__import__("os")]'))
        self.assertFalse(extract('const rows='+json.dumps(self.rows+self.rows)))
        with self.assertRaises(ValueError):calculate(self.rows,'summary',field='price')

class VolumeLayout(unittest.TestCase):
    def test_positional_schema(self):
        rows=[['2024-06-03',10,11,9,10,9,125],['2024-06-04',10,11,9,11,10,155]]
        src='const raw='+json.dumps(rows)
        self.assertNotIn('volume',extract(src)['raw'][0])
        documented='// [日期, 开, 高, 低, 收, 前收, 成交量(股)]\n'+src
        self.assertEqual(extract(documented)['raw'][0]['volume'],125)
        self.assertNotIn('volume',extract(documented+'; yVol(d[5])')['raw'][0])

    def test_rebuttal(self):
        b=base()
        b['objectiveTerms']=['成交量最大日及单位']
        b['objective']=[[0,'3100400股换算错误，非3.1万手',3]]
        b['score']=.5
        a={'coverage':{},'findings':[],'finance':{'checks':[dict(code='shares',fail=False,
           peak={'value':3100400},shown='3.1',expected='3.1004')]}}
        self.assertEqual(adjudicate(b,a)['score'],1)
        b['objective'][0][1]+='；日期不符'
        self.assertEqual(adjudicate(b,a)['score'],.5)
