from unittest import TestCase
from copy import deepcopy
from kline.legacy.render_check import BASE,OUT,candles,read,fit


class Geometry(TestCase):
    def test_corruption(self):
        if not any((BASE/'draw').glob('*.json')):
            self.skipTest("requires local archive BASE/'draw'")
        f='kline_02__r01.json'
        bars=candles(read(BASE/'draw'/f)['plots'][0])
        view=read(OUT/'market'/f)['view']
        self.assertEqual(fit(bars,view)['status'],'吻合')
        dropped=fit(bars[:15]+bars[16:],view)
        self.assertEqual(dropped['missing'],[sorted(view)[15]])
        shifted=[[x[0],*y[1:]] for x,y in zip(bars,bars[1:]+bars[:1])]
        self.assertNotEqual(fit(shifted,view)['status'],'吻合')
        altered=deepcopy(bars)
        altered[20][1]-=15
        self.assertEqual(fit(altered,view)['bad'],[sorted(view)[20]])

    def test_dev(self):
        if not any((BASE/'dev').glob('*.json')):
            self.skipTest("requires local archive BASE/'dev'")
        runs=list((BASE/'dev').glob('*.json'))
        self.assertEqual(len(runs),65)
        self.assertEqual(sum(read(p)['checked'] for p in runs),5779)
        self.assertEqual(read(BASE/'dev/kline_extra_K04__r03.json')['bad'],['2026-04-07','2026-04-08'])
