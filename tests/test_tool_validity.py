import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from kline.scoring.tool_validity import geometry,evaluate_hover,annotate,supplement


def state(n,m):
    return dict(w=100,bars=[(100*i/n,3) for i in range(n)],series=[0]*m)


class ToolValidity(unittest.TestCase):
    def measure(self,n,m,coords=(.25,.75)):
        base=state(n,m)
        samples=[dict(frac=x,lost=0,candles=0) for x in coords]
        return evaluate_hover(base,samples,[geometry(base)]*len(samples)),samples

    def test_zero(self):
        info,rows=self.measure(60,60)
        self.assertEqual(info['status']['candles'],'measured')
        self.assertEqual(rows[0]['candles'],0)
        self.assertFalse(info['fallback'])

    def test_incomplete(self):
        for n,m in [(0,0),(2,0),(8,100),(30,7)]:
            info,rows=self.measure(n,m)
            self.assertTrue(info['fallback'])
            self.assertIsNone(rows[0]['candles'])
            self.assertIsNone(rows[0]['lost'])
        for coords in ([],[.5,.5]):
            self.assertTrue(self.measure(30,30,coords)[0]['fallback'])

    def test_price_only(self):
        info,rows=self.measure(2,60)
        self.assertEqual(info['status']['candles'],'measured')
        self.assertIsNone(rows[0]['lost'])
        self.assertEqual(rows[1]['candles'],0)

    def test_disappear(self):
        rows=[dict(frac=.1,lost=0,candles=0)]
        evaluate_hover(state(10,10),rows,[geometry(state(0,0))])
        self.assertIsNone(rows[0]['candles'])

    def test_inputs(self):
        for answer,status in [({'error':'x'},'failed'),({'series':{}},'unverified'),
                              ({'series':{'a':[2]}},'listed'),({'calculation':{}},'computed')]:
            self.assertEqual(annotate(dict(tool='calculate'),answer)['validity']['status'],status)
        self.assertEqual(annotate(dict(tool='view'),{'image':'a'})['validity']['status'],'captured')

    def test_references(self):
        with TemporaryDirectory() as name:
            for s in ('start','left','right'):
                (Path(name)/(s+'.jpg')).write_bytes(b'x')
            def verify(ids):
                return supplement(lambda *_:dict(status='candidate',frames=ids,why='visual'),name,dict(left=.2,right=.8))
            for ids in ([],['left','left'],['left','unknown'],['start','right']):
                with self.assertRaises(ValueError):verify(ids)
            self.assertEqual(verify(['left','right'])['status'],'candidate')

    def test_advisory(self):
        from kline.scoring.formal_reward import adjudicate
        from tests.test_formal_reward import base,audit
        impact=audit()
        impact['coverage']['overlayMeasurement']=dict(review=dict(
            status='candidate',frames=['left','right'],why='两处遮挡'))
        r=adjudicate(base(),impact)
        self.assertEqual(r['score'],1)
        self.assertFalse(r['confirmed'])
        self.assertEqual(r['advisory'][0]['code'],'overlay_visual')

    def test_no_comparison(self):
        from experiments.qc.impact import finish_measurements
        r=dict(coverage={'brush':[True,True]},finance={'checks':[]})
        finish_measurements(r,None,None)
        c=r['coverage']
        self.assertEqual(c['financeMeasurement']['status'],'unverified')
        self.assertEqual(c['interactionMeasurement'],dict(pan='not_run',brush='response_only'))
        self.assertEqual(c['overlayMeasurement']['status']['lost'],'unverified')
