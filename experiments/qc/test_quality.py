import unittest
from .quality import dedup
from .general import charge

class Quality(unittest.TestCase):
    def test_cross_group(self):
        from test_atomic_formal import AtomicFormal as Fixture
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
