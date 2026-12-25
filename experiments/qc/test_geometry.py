from .geometry import detect,candidates,adjudicate
from tempfile import TemporaryDirectory
from pathlib import Path
import json,unittest


class TestGeometry(unittest.TestCase):
    def test_contacts(self):
        candles=[('rect',[(10*i,10),(10*i+5,25)],'') for i in range(8)]
        candles=[(k,[p[0],(p[1][0],25+i)],t) for i,(k,p,t) in enumerate(candles)]
        line=('stroke',[(4*i,15) for i in range(20)],'')
        volume=[('rect',[(i*10,40),(i*10+5,60)],'') for i in range(8)]
        labels=[('text',[(11,y),(25,y+7)],'价格') for y in [15,45]]
        marker=('fill',[(12,14),(17,18),(12,22)],'')
        self.assertEqual({x['kind'] for x in detect([line,*candles,*volume,*labels,marker])},
                         {'marker_text','line_under_body','volume_text','candle_text'})
        self.assertFalse(list(detect([*candles,line])))

    def test_dates(self):
        with TemporaryDirectory() as tmp:
            f=Path(tmp)/'wheel0.json'
            for a,b,expected in [('2024年','2025年',1),('09-01','2026-09-01',0),('1月','11月',1)]:
                f.write_text(json.dumps([[['text',[[1,1],[10,8]],s] for s in (a,b)]]))
                self.assertEqual(len(candidates(tmp,True)),expected)

    def test_no_double_penalty(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'e').write_bytes(b'img')
            frames=[dict(id=1,call={},result=dict(image='e',review_only=[dict(kind='date_overlap'),dict(kind='axis_collision')]))]
            def ask(*args):
                return dict(rows={str(i):[.5,'description',1] for i in range(1,4)})
            adjudicate(ask,'q',{'axis':'axis'},frames,p,[],1,p/'result.json')
            self.assertEqual(json.loads((p/'result.json').read_text())['score'],.5)
