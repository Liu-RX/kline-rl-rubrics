import unittest
from kline.scoring.formal_reward import reprice
from tests.test_reward_schemes import fixture
from experiments.qc.merge_match import paid


class TestSymptoms(unittest.TestCase):
    def test_shared_evidence(self):
        d=fixture('S2','S1','DROP')
        for row,text in zip(d['ledger'],['轴','日期','撤销']):
            row.update(group=0,why=text,review=text,ref=[1])
        d['ledger'][0]['stateEvidence']=[dict(kind='pair',stage='goals',level='S1',why='错日',frames=['price0','volume0'])]
        reprice(d)
        self.assertEqual(d['rewardScores']['B'],.9)
        self.assertEqual(paid(d),{'A0':'轴 错日 日期'})
        self.assertEqual(len(d['rootSymptoms']['A0']),3)
        d['ledger'][1].update(actual='DROP',value=1)
        reprice(d)
        self.assertNotIn('日期',paid(d)['A0'])
        self.assertEqual(len(d['rootSymptoms']['A0']),2)

    def test_legacy_no_backfill(self):
        d=fixture('S2','S2')
        a,b=d['ledger']
        a.update(points=1,why='实扣')
        b.update(points=0,why='旧描述',group=0)
        self.assertEqual(paid(d),{'A0':'实扣'})
