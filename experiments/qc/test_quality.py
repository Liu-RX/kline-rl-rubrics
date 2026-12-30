import unittest
from .quality import dedup
from .general import charge

class Quality(unittest.TestCase):
    def test_cross_group(self):
        from tests.test_atomic_formal import AtomicFormal as Fixture
        t=Fixture();t.setUp()
        d=charge(t.judge([]),lambda *_:dict(groups=[[1,1],[2,2]]),
                 [dict(code='render',level=s,why='覆盖') for s in ('S2','S1')])
        dedup(d,lambda *_:dict(pairs=[['G01','G02','同一遮挡']]),None,None,None)
        self.assertEqual(d['merged']['G01']['target'],'G02')
        self.assertEqual(sum(a['points']>0 for a in d['ledger']),1)
        self.assertEqual(d['cap'],.8)

    def test_prices(self):
        from .quality_scores import scores
        d=dict(ledger=[dict(id=str(i),group=i,actual=s,why='',points=1) for i,s in enumerate(['S0','S1','S2'])],score=.5,uncapped=.9)
        d['ledger'].append(dict(group=2,actual='S2',points=0))
        self.assertEqual(scores(d)['fixed'],69)
        self.assertEqual(scores(d)['hybrid'],65)
        d['ledger'][0]['gate']=True
        self.assertEqual(scores(d)['fixed'],0)

    def test_combined_distinct_only_when_unchanged(self):
        import os
        from unittest.mock import Mock,patch
        from tests.test_atomic_formal import AtomicFormal
        fixture=AtomicFormal()
        fixture.setUp()
        for extra,change,count in [({'pairs':[]},False,1),({},False,2),
                                   ({'pairs':[[1,2,'疑似重复']]},False,2),({'pairs':[]},True,2)]:
            with self.subTest(extra=extra,change=change), patch.dict(os.environ,QC_COMBINE_ROOTS='1'):
                d=charge(fixture.judge([]),None,[dict(code='render',level='S1',why='图例覆盖')])
                ask=Mock(side_effect=[dict(groups=[[1,2]],**extra),dict(pairs=[])])
                d=charge(d,ask,[dict(code='supplemental_interaction',level='S1',why='日期错误')],combine=True)
                if change:d['ledger'][-1]['why']+='；补充证据'
                scores=d['rewardScores'].copy()
                d=dedup(d,ask,None,None,None)
                self.assertEqual(ask.call_count,count)
                self.assertNotIn('_distinctRoots',d)
                self.assertEqual(d['rewardScores'],scores)

    def test_combination_keeps_severity_guards_independent(self):
        import os
        from unittest.mock import Mock,patch
        from tests.test_atomic_formal import AtomicFormal
        from .general import CLUSTER
        fixture=AtomicFormal()
        fixture.setUp()
        with patch.dict(os.environ,QC_COMBINE_ROOTS='1'):
            for code,level in [('gate_redirect','S1'),('stale','S1'),('overlay','S0')]:
                with self.subTest(code=code):
                    d=charge(fixture.judge([]),None,[dict(code=code,level='S2',why='已核实影响')])
                    ask=Mock(side_effect=[dict(groups=[[1,2]],pairs=[]),dict(pairs=[])])
                    d=charge(d,ask,[dict(code='supplemental_interaction',level=level,why='新损害')],combine=True)
                    self.assertEqual(ask.call_args.args[0],CLUSTER)
                    dedup(d,ask,None,None,None)
                    self.assertEqual(ask.call_count,2)
