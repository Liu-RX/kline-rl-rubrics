import tempfile,unittest
from pathlib import Path
from .hold_metrics import measures,QS
from .financial import calculate
from .prepare import prepare
from .evaluate import preview

class Holdout(unittest.TestCase):
    def test_missing_window(self):
        self.assertIn('未执行',calculate(Path('.'),'截至2025-01-03最近三天')['note'])

    def test_preview(self):
        import json
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            w=path/'work'
            w.mkdir()
            for name in ['page.html','final_answer.md','trajectory.json','model_config']:
                (w/name).write_text('data')
            job=path/'job'
            prepare(w,'q',dict(objective=['x'],subjective=['y']),job,'qwen4-max')
            preview(job)
            self.assertNotIn('trajectory.json',[p.name for p in (job/'preview').iterdir()])
            self.assertFalse((job/'preview/model_config').exists())
            (job/'preview/page.html').write_text('changed')
            self.assertEqual((job/'submission/page.html').read_text(),'data')
            self.assertIn('preview',json.loads((job/'spec.json').read_text())['inputs'])

    def test_blind_labels_dont_set_scores(self):
        k=QS[0]+'__r01'
        data={k:dict(rows=[dict(score=1),dict(score=.5)],score=.75)}
        s=measures(data|{QS[0]+'__r02':data[k]},
              {k:{'1':dict(visual=False,score=0),'2':dict(visual=True,score=.5)}})
        self.assertEqual([s['bad'],s['hit'],s['agree'],s['avg']],[1,0,1,.75])

    def test_structured_review(self):
        from .referee import decisions
        rejected=dict(id=1,decision='reject',why='counts agree')
        confirmed=dict(id=2,decision='confirm',why='missing',required='5 rows',observed='3 rows')
        self.assertEqual(decisions(dict(decisions=[rejected,confirmed]),{1,2}),[confirmed])
        self.assertIsNone(decisions(dict(confirmed=[rejected]),{1}))
        self.assertIsNone(decisions(dict(decisions=[rejected,rejected]),{1,2}))
        self.assertIsNone(decisions(dict(decisions=[dict(confirmed,observed='')]),{2}))
