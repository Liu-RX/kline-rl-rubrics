import unittest
from .goal_probe import paired_boxes
from .state_review import validate,apply
from test_reward_schemes import fixture
from formal_reward import reprice


class Goals(unittest.TestCase):
    def test_regions(self):
        a=dict(x=50,y=30,w=550,h=240)
        b=dict(a,y=300,h=100)
        self.assertEqual(paired_boxes([a,a,b]),(a,b))
        self.assertEqual(paired_boxes([a,dict(b,x=250)]),(a,None))

    def test_references(self):
        def check(kind,ids):
            issue=dict(kind=kind,level='S1',frames=ids,same='',why='test')
            return validate(dict(checks='x',issues=[issue]),'goals',dict(frames=dict.fromkeys(ids)),{})
        self.assertTrue(check('pair',['price0','volume1'])['held'])
        self.assertTrue(check('pair',['price1','volume1'])['accepted'])
        self.assertTrue(check('reach',['full','slider0'])['held'])
        self.assertTrue(check('reach',['slider1','early','late'])['accepted'])
        self.assertEqual(check('zoom',['scale15','deep'])['accepted'][0]['level'],'S2')

    def test_apply(self):
        d=reprice(fixture('S1'))
        issue=dict(kind='reach',level='S1',frames=['slider1','early','late'],why='test',same='')
        report=dict(accepted=[issue,dict(issue,same='A0')])
        out=apply(d,report,'goals','.')
        self.assertEqual(out['rewardScores']['B'],.8)
        self.assertEqual(d['rewardScores']['B'],.9)
        self.assertEqual(len(out['ledger']),2)
        self.assertIs(apply(out,report,'goals','.'),out)
