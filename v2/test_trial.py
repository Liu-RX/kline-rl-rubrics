import unittest
from decimal import Decimal as D
from .ledger import comparison,market
from .trial_report import metrics


class Trial(unittest.TestCase):
    def test_rounding(self):
        self.assertEqual(comparison('delta',D('.383546'),'+0.39'),0)
        self.assertEqual(comparison('delta',D('.385'),'+0.39'),1)
        self.assertEqual(comparison('bias_pct',D('-1.26997'),'−1.27%'),1)
        self.assertIsNone(comparison('bias_pct',D('-1.26997'),'−1.27'))
        self.assertEqual(comparison('drawdown_pct',D('10.924'),'-10.92%'),1)

    def test_anchor(self):
        rows=[dict(date=f'2026-01-{d:02}',close=str(d),factor='2') for d in range(1,24)]
        def source(symbol,values):
            return dict(symbol=symbol,fields=['factor'],path='source'),values
        sources={'a':source('TEST.X',rows),'b':source('OTHER',rows)}
        plan=dict(symbol='TEST',start=rows[19]['date'],end=rows[-1]['date'],anchor='2026-01-25')
        with self.assertRaises(ValueError):market(sources,plan)
        sources['c']=source('TEST.X',[dict(date=plan['anchor'],factor='4',close='7')])
        vals,meta=market(sources,plan)
        self.assertEqual(vals['warm_ma'],D('5.25'))
        self.assertEqual(vals['delta'],D('4.75'))
        self.assertEqual(meta['warmup'],19)
        sources['d']=source('TEST.X',[dict(rows[0],close='8')])
        with self.assertRaises(ValueError):market(sources,plan)

    def test_intersection(self):
        def run(a,b,c):
            return 'q',dict(rows=[dict(id=i,score=v,kind='visual' if i==2 else 'read') for i,v in enumerate([a,b,c])])
        records=[run(1,0,.5),run(1,None,1),run(1,1,1)]
        self.assertEqual(metrics(records,True)['different'],0)
        self.assertEqual(metrics(records,False)['different'],2)
        self.assertEqual(metrics(records,True)['common'],1)

    def test_lot_scaling(self):
        from .lot_check import lots
        self.assertEqual(lots('123456789','123.46','万手'),1)
        self.assertEqual(lots('123456789','1,234,568','手'),1)
        self.assertEqual(lots('123456789','123.46','手'),0)

    def test_no_cross_anchor_comparison(self):
        from .verdict import rebased
        values=dict(close0=D('30'),bias_pct=D('5'))
        self.assertEqual(rebased(values,dict(base='2'),''),dict(bias_pct=D('5')))
        self.assertEqual(rebased(values,dict(base='2'),'基准日因子 3')['close0'],D('20'))

    def test_mandatory_vote(self):
        from .verdict import vote_on
        from unittest.mock import patch
        def response(score,key):
            return dict(rows={'1':[score,key,'检查字段','低']}),{}
        with patch('v2.verdict.ask',side_effect=[response(None,'a'),response(.5,'a'),response(0,'a')]):
            self.assertEqual(vote_on('query',[('rule',False)],{'a':'text'},{},'model')[0]['score'],0)
        with patch('v2.verdict.ask',return_value=response(1,'a')):
            with self.assertRaises(ValueError):vote_on('query',[('rule',True)],{'a':'text'},{},'model')
