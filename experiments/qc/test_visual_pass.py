import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import json
from kline.scoring.visual_pass import coverage,compile_visual,grade,focus


class VisualTest(unittest.TestCase):
    def test_static(self):
        self.assertEqual(set(compile_visual('绘制日线',['x'])),{'mark','axis','edge','requirements'})
        self.assertFalse(compile_visual('成交量',[]))

    def test_hint_is_bound_to_exact_frame(self):
        events=[dict(call=dict(tool='frame',shot=s),result={}) for s in ['wheel0','wheel1']]
        history=[dict(call=dict(tool='verify'),result=dict(observations=[
            dict(id='A',shot='wheel0',risk=True,evidence={'x':5})]))]
        _,frames=focus({'axis':'axis'},events,history)
        self.assertEqual(frames[0]['result']['review_only'],[{'x':5}])
        self.assertEqual(frames[1]['result'],{})
        self.assertEqual(events[0]['result'],{})

    def test_state(self):
        events=[dict(id=1,call=dict(tool='frame',shot='wheel0'),result=dict(error='failed',image='a')),
                dict(id=2,call=dict(tool='view',width=760),result={}),
                dict(id=3,call=dict(tool='frame',shot='wheel1'),result=dict(image='b'))]
        seen,missing=coverage(events,{'range':''},True,[dict(id='A',shot='wheel0')])
        self.assertEqual(seen,{'zoom':3})
        self.assertEqual(set(missing),{'default','narrow','pan','leftEdge','rightEdge','probe:wheel0'})

    def test_weight_and_reference(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'e').write_bytes(b'img')
            refs=[dict(id=1,call=dict(tool='view'),result=dict(image='e'))]
            ids=iter([4,1])
            def ask(prompt,payload,imgs):
                return dict(rows={'1':[0,'a',next(ids)],'2':[1,'b',1]})
            grade(ask,'q',dict(a='a',b='b'),refs,p,[[1,'ok',1]],1,p/'out.json')
            self.assertEqual(json.loads((p/'out.json').read_text())['score'],.75)
