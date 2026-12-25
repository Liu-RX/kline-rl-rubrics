from unittest import TestCase
from .extended import overlaps
from .aggregation import scores


class Tests(TestCase):
    def test_boundary(self):
        ops=[('text',[(7,12),(25,25)],'最高'),('fill',[(87,13),(95,24),(102,13)],'')]
        self.assertEqual({x['kind'] for x in overlaps(ops,[10,10,100,100])},{'canvas_edge','marker_edge'})
        self.assertFalse(list(overlaps(ops,[0,0,120,100])))

    def test_wick_and_label(self):
        ops=[('stroke',[(35,20),(35,58)],''),('rect',[(32,32),(38,51)],''),
             ('rect',[(20,19),(60,40)],''),('text',[(22,20),(41,30)],'价格')]
        self.assertEqual({x['kind'] for x in overlaps(ops,[0,0,100,100])},{'wick_text','label_background'})

    def test_fixed(self):
        d=dict(rules={'axis':'','mark':''},rows=[[0],[1]],visualWeight=2,objective=[[1],[0]],score=.5,
               checks=[dict(target='axis',hint=dict(kind=k),row=[v]) for k,v in [('date_overlap',0),('date_overlap',.5),('axis_collision',.5)]])
        self.assertEqual(scores(d),dict(minimum=.5,additive=.375,capped=.4375))
        d['checks']=[dict(target='axis',hint=dict(kind=k,label='10/21'),row=[0]) for k in ('date_clip','canvas_edge')]
        self.assertEqual(set(scores(d).values()),{.5})
