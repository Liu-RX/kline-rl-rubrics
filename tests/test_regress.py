"""Tests for the scored comparison, including negative controls."""
from unittest import TestCase
from kline.legacy.regress_judge import *
from kline.legacy.regress_claims import underwater

class Regression(TestCase):
    def test_conflict(self):
        with self.assertRaises(ValueError):
            accept({'1':[1,'later succeeded']},{'1':'hover'},{'1':['first failed']})

    def test_direction(self):
        self.assertEqual([hue(x) for x in ['#98a3b8','rgba(25,195,125,0.9)','#d64550']],['灰','绿','红'])
        self.assertEqual(underwater({d:dict(c=x) for d,x in enumerate([3,2,1,3,2])}),2)

    def test_invalid_rectangle(self):
        self.assertEqual(volume([dict(boxes=[[1,math.nan,1,'#123456',2]])],{'d':dict(v=3)}),[])

    def test_coverage(self):
        if not any((OUT/'published').glob('*.json')):
            self.skipTest("requires local archive OUT/'published'")
        records=list((OUT/'published').glob('*.json'))
        self.assertEqual(len(records),25)
        for f in records:
            d=read(f)
            self.assertEqual(d['rows'][-2:],read(BASE/'judge'/f.name)['rows'][-2:])
            for k in d['facts']:self.assertEqual(d['rows'][int(k)-1][0],0)
            for s in d['series'].values():
                self.assertEqual(s['matched'],s['expected'])
                self.assertEqual(s['status'],'吻合')

    def test_known_cases(self):
        if not any((OUT/'published').glob('*.json')):
            self.skipTest("requires local archive OUT/'published'")
        for tid,indices in [('10__r01',[10]),('10__r02',[24]),('10__r03',[24]),('10__r05',[25]),
                            ('extra_K05__r03',[19]),('extra_K06__r02',[16]),('extra_K07__r04',[13])]:
            d=read(OUT/'published'/('kline_'+tid+'.json'))
            for i in indices:self.assertEqual(d['rows'][i-1][0],0)
        d=read(OUT/'published/kline_10__r05.json')
        self.assertEqual([r[0] for r in d['rows'][20:22]],[1,1])
        self.assertTrue(read(OUT/'published/kline_10__r04.json')['notes'])
