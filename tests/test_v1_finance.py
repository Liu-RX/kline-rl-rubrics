import unittest
from kline.scoring.v1_finance import disclosure

class FactorDisclosure(unittest.TestCase):
    def test_unchanged(self):
        self.assertTrue(disclosure('2024-02-29 复权因子跳变',lambda d:'1'))
    def test_insufficient(self):
        for sentence in ('2024-03-01 为基准日','2024-03-01除权除息','若2024-03-01因子由1变为2','2024-02-31复权因子跳变'):
            self.assertIsNone(disclosure(sentence,lambda d:'1'))
    def test_missing_or_changed(self):
        for prev in (None,'2'):
            self.assertIsNone(disclosure('2024-03-01 复权因子跳变',{'2024-03-01':'1','2024-02-29':prev}.get))
