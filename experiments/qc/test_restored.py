from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from .restored import score

class RestoredTest(TestCase):
    def test_bind_retry_merge_and_weight(self):
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            folder=home/'probes'/'demo'
            folder.mkdir(parents=True)
            for name in ('E1','rest','wheel0'):
                ((folder if name=='E1' else home)/(name+'.jpg')).write_bytes(b'jpg')
            frames=[dict(id=1,call=dict(tool='view'),result=dict(image='E1.jpg'))]
            primary=dict(kind='axis_collision',shot='rest',region=(1,2,4,5))
            additional=dict(kind='canvas_edge',shot='wheel0',label='date',region=(0,0,3,4))
            calls=[]
            def ask(prompt,payload,imgs):
                calls.append(len(imgs))
                if len(imgs)==1:
                    self.assertNotIn('rows',payload)
                    return {'rows':{'1':[0,'cropped',3]}}
                result={str(i):[1,'ok',1] for i in payload['rules']}
                result[str(len(result))]=[.5,'overlap',1 if len(calls)==1 else 2]
                return dict(rows=result)
            with patch('experiments.qc.geometry.candidates',return_value=[primary]), \
                 patch('experiments.qc.extended.extra',return_value=[additional]), \
                 patch('experiments.qc.restored.extra',return_value=[additional]):
                d=score(ask,home,'demo','悬停拖动查看成交量',['chart'],[[1,'ok',1]],home,frames,[])
            self.assertEqual(calls,[2,2,1])
            self.assertEqual(len(d['rules']),7)
            self.assertEqual([r['row'][2] for r in d['checks']],[2,3])
            self.assertEqual(d['rows'][1][0],.5)
            self.assertEqual(d['rows'][2][0],0)
            self.assertAlmostEqual(d['score'],(1+5.5/7)/2)
