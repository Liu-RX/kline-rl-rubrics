from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from .severity import LEVELS,make
from .severity_report import measure

class Severity(unittest.TestCase):
    def test_one_variable(self):
        with TemporaryDirectory() as tmp:
            for q in ('d1','t1','t2'):
                out=Path(tmp)/q
                cases={k:make(q,k,out/k) for k in LEVELS}
                clean=cases['base'][0].read_text()
                self.assertEqual(clean,cases['repeat'][0].read_text())
                csv={(p.parent/'quotes.csv').read_bytes() for p,_ in cases.values()}
                self.assertEqual(len(csv),1)
                for k,(p,v) in cases.items():
                    self.assertEqual(v['expected']!=v['shown'],k=='value')
                    self.assertEqual(sum(x!=y for x,y in zip(clean.splitlines(),p.read_text().splitlines())),int(k not in ('base','repeat')))
    def test_pairs(self):
        d=measure(dict(base=100,repeat=98,style=99,date=97,axis=92,pan=91,value=89))
        self.assertEqual(d['noise'],2)
        self.assertEqual(d['losses']['date'],2)
        self.assertEqual(len(d['primary']),9)
        self.assertEqual(set(d['primary'].values()),{'同向'})
        self.assertEqual(len(d['secondary']),2)
        d=measure(dict(base=100,repeat=98,style=99,date=97,axis=92,pan=99,value=92))
        self.assertEqual(d['primary']['pan-正常'],'同分')
        self.assertEqual(d['primary']['pan-S2'],'反向')
        self.assertEqual(d['secondary']['value'],'同分')
