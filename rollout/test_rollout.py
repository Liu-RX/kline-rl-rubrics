from pathlib import Path
import json, tempfile, unittest
from .prepare import prepare,write
from .check import check


class Contract(unittest.TestCase):
    def test_blind(self):
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)/'work'
            work.mkdir()
            for name in ['a.html','final_answer.md','user_profile.json','trace.json','model_config']:
                (work/name).write_text('example')
            case=Path(tmp)/'case'
            prepare(work,'question',dict(objective=['text'],subjective=['chart']),case,'model')
            self.assertEqual(set(json.loads((case/'hashes.json').read_text())),{'a.html','final_answer.md'})
            spec=json.loads((case/'spec.json').read_text())
            self.assertTrue(spec['components']['browser'])
            self.assertEqual(spec['network_mode'],'no-network')
            self.assertFalse(spec['mock'])
            rows=[dict(id=n,score=1,confidence='高',why='evidence',dimension='V',shot='view.png') for n in [1,2]]
            def run():
                write(case/'result.json',dict(rows=rows,paths=[dict(entry='chart',action='zoom',before='10',after='5')]))
                return check(case,case)
            with self.assertRaises(FileNotFoundError):run()
            (case/'view.png').write_bytes(b'\x89PNG\r\n\x1a\n')
            rows[1]['score']=.5
            self.assertEqual(run()['score'],.75)
            rows[0]['score']=None
            with self.assertRaises(ValueError):run()
            rows[0]['score']=1
            (case/'submission'/'a.html').write_text('modified')
            with self.assertRaises(ValueError):run()

    def test_ties(self):
        from .metrics import pair_stats
        runs=[dict(rows=[dict(score=x),dict(score=y)]) for x,y in [(1,0),(0,1),(1,.5)]]
        self.assertEqual(pair_stats(runs,2)['different'],2)
        self.assertEqual(pair_stats(runs,1)['different'],2)
        self.assertAlmostEqual(pair_stats(runs,2)['gap'],1/6)

    def test_factor_only(self):
        from .anchor_audit import factor_at
        from v2.workspace import Workspace
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'data.json'
            table=dict(time=['2020-01-02'],thscode='X',table=dict(ths_af_stock=[2]))
            write(p,dict(tables=[table]))
            self.assertEqual(factor_at(Workspace(p.parent),'X','2020-01-02'),'2')
            write(p,dict(tables=[table,dict(table,table=dict(ths_af_stock=[3]))]))
            self.assertIsNone(factor_at(Workspace(p.parent),'X','2020-01-02'))
