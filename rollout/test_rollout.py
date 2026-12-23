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
