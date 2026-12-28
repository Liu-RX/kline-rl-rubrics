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
