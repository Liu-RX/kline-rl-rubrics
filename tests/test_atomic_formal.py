import unittest
from kline.generation.rubric_atoms import frozen_atoms,agent_spec
from kline.scoring.formal_reward import adjudicate,review_losses
from tests.test_formal_reward import base,audit

class AtomicFormal(unittest.TestCase):
    def setUp(self):
        def compile_reply(*_):
            return dict(atoms=[[1,'S0','甲','证据甲'],[1,'S1','乙','证据乙'],[2,'S2','颜色','图']])
        self.a=frozen_atoms('题目',dict(objective=['甲乙'],subjective=['颜色']),compile_reply)
        self.b=base()
        self.b.update(objectiveTerms=agent_spec(self.a)['objective'],objective=[[1,'ok',1],[1,'ok',1]])
    def judge(self,review,impact=None,visual=1):
        return review_losses(adjudicate(self.b,impact or audit()),self.a,[[visual,'图',1]],'题目',
                             lambda *_:dict(reviews=review))
    def test_unconfirmed(self):
        self.b['objective'][0][0]=0
        r=self.judge([['A01','S2',1,'次要损失']])
        self.assertEqual((r['cap'],r['rewardScores']['A'],r['severity']),(1,.75,'S2'))
        self.assertEqual(self.judge([['A01','DROP',1,'未证实']])['score'],1)
    def test_repeat(self):
        for item in self.b['objective']:item[0]=0
        rows=[['A01','S0',1,'共同'],['A02','S1',1,'共同']]
        self.assertEqual(self.judge(rows)['rewardScores']['A'],.75)
        rows[1][2]=2
        self.assertEqual(self.judge(rows)['rewardScores']['A'],.5)
    def test_cap_and_binding(self):
        for code,level,cap in [('overlay','S1',.8),('empty','S0',.5)]:
            i=4 if code=='overlay' else 5
            r=self.judge([[f'R{i}','DROP',1,'撤销']],audit(code))
            self.assertEqual((r['uncapped'],r['rewardScores']['A'],r['severity']),(.875,cap,level))
    def test_visual_budget(self):
        self.b['rows'][0][0]=0
        r=self.judge([['A03','S2',1,'甲'],['R3','S1',2,'乙']],visual=0)
        self.assertAlmostEqual(r['rewardScores']['A'],.5)
    def test_gate(self):
        self.a[0]['gate']=True
        self.b['objective'][0][0]=0
        self.assertEqual(self.judge([['A01','S1',1,'无法打开']])['score'],0)
    def test_validation(self):
        with self.assertRaises(ValueError):self.judge([],visual=0)
        with self.assertRaises(ValueError):self.judge([['A01','S2',1,'错位']],visual=0)
