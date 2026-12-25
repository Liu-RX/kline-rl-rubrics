import unittest
from .root_review import validate,aggregate,merge

class Tests(unittest.TestCase):
    def setUp(self):
        self.a=dict(ids=[1],rule=1,ref=5,value=.5,why='a')
        self.b=dict(ids=[2],rule=1,ref=7,value=0,why='b')

    def test_invalid(self):
        proposals={1:dict(ref=5),2:dict(ref=7)}
        for groups in ([self.a],[self.a,self.a],[self.a,dict(self.b,ref=5)],[self.a,dict(self.b,value=.2)]):
            with self.assertRaises(ValueError):validate(dict(groups=groups),proposals,2)

    def test_merge(self):
        g=merge([self.a,self.b],[[2,1]])[0]
        self.assertEqual((g['value'],g['refs'],g['ids']),(0,[5,7],[1,2]))
        with self.assertRaises(ValueError):merge([self.a,dict(self.b,rule=2)],[[1,2]])

    def test_scoring(self):
        scores=aggregate(2,[self.a,self.b],[[1],[0]])
        self.assertEqual([s['score'] for s in scores.values()],[.5,.375,.4375])
        self.assertEqual(aggregate(1,[self.a,self.b],[[1]])['additive']['score'],.5)
