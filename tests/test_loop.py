import unittest
from kline.legacy.loop_publish import LOOP,read,verify_tip,explain_precision

class ReviewTests(unittest.TestCase):
    def test_initial_tip(self):
        rule='悬浮框 OHLC 昨收 股单位 MA5 MA20'
        tip='2026-05-21\n开盘\n7.289\n最高\n7.437\n最低\n6.793\n收盘\n6.823\n昨收\n7.189\n涨跌幅\n-5.09%\n成交量\n200,828,639 股\nMA5\n7.176\nMA20\n7.165'
        detail=verify_tip(rule,tip)
        self.assertIn('-5.0911',detail)
        self.assertIsNone(explain_precision(detail,{'a':dict(error=.013)}))
        self.assertIn('2 天',explain_precision(detail,{'a':dict(error=.013,actual=-5.09,expected=-5.103),'b':dict(error=.006)}))
        self.assertIsNone(verify_tip(rule,tip.replace('-5.09','-5.11')))
        self.assertIsNone(verify_tip(rule,tip.split('MA20')[0]))

    @unittest.skipUnless((LOOP/'published').exists(),'requires local captures')
    def test_replay(self):
        if not any((LOOP/'published').glob('*.json')):
            self.skipTest("requires local archive LOOP/'published'")
        runs=list((LOOP/'published').glob('*.json'))
        self.assertEqual(len(runs),25)
        for f in runs:
            r=read(f)
            self.assertTrue(r['blind'])
            self.assertEqual(len(r['rules']),len(r['rows']))
            self.assertEqual(len(r['firstPass']),len(r['rows']))
            self.assertAlmostEqual(r['score'],sum(x[0] for x in r['rows'])/len(r['rows']))
            for key in r['facts']:
                self.assertEqual(r['rows'][int(key)-1][0],0)
        apple=read(LOOP/'published/kline_01__r01.json')
        self.assertEqual(apple['rows'][-4][0],0)
        self.assertIn('期末收盘',apple['rows'][-4][1])
        self.assertTrue(any('333.02' in t for t in apple['crops']))

    def test_replay_screenshots(self):
        runs=list((LOOP/'published').glob('*.json'))
        if not runs or not any((LOOP/'shots').rglob('*.png')):
            self.skipTest('requires local loop screenshot archive')
        for f in runs:
            for p in read(f)['shots'].values():
                self.assertTrue((LOOP/'dashboard'/p).is_file())
