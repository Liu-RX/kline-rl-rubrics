import unittest
from .scoring import calc,validate

def example():
    return dict(objectiveTerms=['拖动','价格'],objective=[[0,'无法平移',1],[1,'通过',1]],
                visualWeight=1,rules={'U':'平移'},groups=[dict(value=0,rule=1,ref=2,why='图消失')],
                score=1/3)
class ScoreTest(unittest.TestCase):
    def test_conservation(self):
        g=dict(ids=['O1','V1'],dimension='viz',level='S0',why='同一操作')
        d=calc(example(),[g])
        self.assertAlmostEqual(d['merged'],200/3)
        self.assertEqual(d['scores'][1:],[87.5,65,40])
        self.assertEqual(d['capLoss'],25)
        self.assertEqual(calc(example(),[dict(g,level='S3')])['scores'][1:],[100,100,100])
        self.assertEqual(calc(example(),[dict(g,level='S1')])['scores'][1:],[87.5,82,75])
    def test_missing_or_repeated(self):
        for ids in (['O1'],['O1','V1','V1']):
            with self.assertRaises(ValueError):
                calc(example(),[dict(ids=ids,dimension='viz',level='S1',why='x')])
    def test_visual_bucket(self):
        d=example()
        d['groups']*=2
        x=calc(d,[dict(ids=[i],dimension='viz',level='S0',why='x') for i in ['O1','V1','V2']])
        self.assertAlmostEqual(x['merged'],100/3)
        self.assertEqual(x['scores'][1:],[75,0,0])
