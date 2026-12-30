import os
import unittest
from unittest.mock import patch

from kline.scoring.formal_reward import reprice
from experiments.qc.quality_scores import scores


def fixture(*levels):
    return dict(ledger=[dict(id=f'A{i}',actual=s,group=i,value=0,weight=1,gate=False)
                        for i,s in enumerate(levels)],objective=[None]*len(levels),confirmed=[])


class TestSchemes(unittest.TestCase):
    def test_default_and_reselection(self):
        d=fixture('S0','S1','S2')
        with patch.dict(os.environ,clear=True):
            reprice(d)
            self.assertEqual(d['rewardPolicy'],'B')
            self.assertEqual(d['score'],.69)
            self.assertEqual(d['fixedPenalties'],{'A0':20,'A1':10,'A2':1})
            self.assertEqual(d['rewardScores'],dict(A=.25,B=.69,C=.25,D=0))
            for policy in 'ABCD':
                os.environ['KLINE_REWARD_POLICY']=policy
                self.assertEqual(reprice(d)['score'],d['rewardScores'][policy])
                self.assertEqual(scores(d)['cap'],25)
            with self.assertRaises(ValueError):
                reprice(d,policy='F')

    def test_partial_and_confirmed(self):
        d=fixture('S2','S1')
        first,other=d['ledger']
        other.update(group=0,value=.5,confirmed=[dict(level='S0')])
        d['confirmed']=other['confirmed']
        reprice(d,policy='B')
        self.assertEqual(d['score'],.8)
        self.assertEqual(d['rewardScores']['A'],.5)
        self.assertAlmostEqual(d['rewardScores']['C'],2/3)
        self.assertAlmostEqual(d['rewardScores']['D'],2/3-.2)
        self.assertEqual(d['rewardCounts'],dict(S0=1,S1=0,S2=0))
        self.assertEqual(d['fixedPenalties'],dict(A0=20))
        other['gate']=True
        self.assertEqual(set(reprice(d)['rewardScores'].values()),{0})

    def test_boundaries(self):
        self.assertEqual(set(reprice(fixture())['rewardScores'].values()),{1})
        d=reprice(fixture(*(['S0']*7)),policy='B')
        self.assertEqual((d['score'],d['rewardScores']['D']),(0,0))
        d=fixture('DROP','S2')
        self.assertEqual(reprice(d,policy='B')['score'],.99)
