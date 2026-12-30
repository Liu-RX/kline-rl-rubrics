import json,unittest
from .numeric_check import accounts

class Numeric(unittest.TestCase):
    def test_precision_and_failure(self):
        a=dict(metric='mean',date='period',unit='CNY',basis='mean',inputs='close[0:20]',computed=1.2349,shown='1.23')
        result=dict(exit=0,stdout='AUDIT '+json.dumps(a)+'\nAUDIT '+json.dumps(dict(a,computed=1.236))+'\nAUDIT {}')
        self.assertEqual([x['mismatch'] for x in accounts(result)],[False,True])
        self.assertEqual(accounts(dict(result,exit=1)),[])
        for change in [dict(basis=''),dict(shown=1.23),dict(computed='NaN'),dict(shown='-Infinity')]:
            self.assertFalse(accounts(dict(exit=0,stdout='AUDIT '+json.dumps(dict(a,**change)))))

class Review(unittest.TestCase):
    def test_guard(self):
        from .evidence_review import validate
        refs={'hover1','hover1-full','hover2','python'}
        def level(kind,images,checks=[]):
            x=dict(id='B1',target='A01',level='S1',why='x',refs=images,kind=kind,account=1)
            return validate([x],{'B1':{}},{'A01'},refs,checks)[0]['level']
        self.assertEqual(level('overlay',['hover1','hover1-full']),'DROP')
        self.assertEqual(level('overlay',['hover1','hover2']),'S1')
        self.assertEqual(level('calculation',['python']),'DROP')
        self.assertEqual(level('calculation',['python'],[dict(id=1,mismatch=True)]),'S1')
        self.assertEqual(level('render',['missing']),'DROP')

    def test_reprice(self):
        from tests.test_atomic_formal import AtomicFormal
        from .evidence_review import apply
        t=AtomicFormal()
        t.setUp()
        origin=t.judge([])
        x=dict(id='D',target='A01',level='S1',kind='interaction',why='选区错误',refs=['drag1','drag28'])
        score=apply(origin,dict(reviews=[x,dict(x,id='B1')]))
        self.assertEqual(score['cap'],.8)
        self.assertEqual(score['rewardScores']['A'],.75)
        self.assertEqual(score['rewardScores']['B'],.9)
        self.assertEqual(score['score'],score['rewardScores'][score['rewardPolicy']])
        self.assertEqual(sum(a['points']>0 for a in score['ledger']),1)
        self.assertEqual(origin['score'],1)
        self.assertEqual(apply(origin,dict(reviews=[dict(x,level='DROP')]))['score'],1)

    def test_control(self):
        from .evidence_review import validate
        for refs,expect in [(['drag1','drag28'],'DROP'),(['repeat8','repeat28'],'S1')]:
            x=dict(id='D',target='R12',kind='interaction',level='S1',why='步数改变选区',refs=refs)
            self.assertEqual(validate([x],{'D':{}},{'R12'},set(refs),[])[0]['level'],expect)
