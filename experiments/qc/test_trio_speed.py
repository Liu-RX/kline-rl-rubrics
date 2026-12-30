import os,time,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from . import trio_prefetch as early,supplemental
from kline.scoring.atomic import save

class Speed(unittest.TestCase):
    def test_capture_once_and_overlap(self):
        from threading import Barrier
        gate=Barrier(2)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            page=root/'page.html'
            page.write_text('ok')
            def capture(k,p,root):save(root/'B'/k/'observations.json',{})
            def judge(*args):
                gate.wait(timeout=3)
                return {'issues':[]}
            def work(arm):return supplemental.collect('test',dict(path=str(page),query='q'),root,None,arm)
            with patch.object(supplemental,'capture',side_effect=capture) as cap, patch.object(supplemental.rescue,'judge_b',side_effect=judge),patch('experiments.qc.rescue_code.judge_c',side_effect=judge):
                with ThreadPoolExecutor(2) as pool:list(pool.map(work,'BC'))
                cap.assert_called_once()
                self.assertEqual(work('B'),work('C'))
    def test_once_per_context(self):
        with TemporaryDirectory() as tmp,patch.dict(os.environ,QC_TRIO_LAUNCH='first'),patch.object(early.run.api,'model','test',create=True),patch.object(early.run.api,'reasoning_effort','high',create=True),patch.object(early,'collect',return_value={'ok':1}) as fn:
            root=Path(tmp);page=root/'page.html';page.write_text('a')
            def work(ctx):return early.once(page,'q',root,None,ctx)
            with ThreadPoolExecutor(4) as pool:
                self.assertEqual(list(pool.map(work,'xxxx')),[{'ok':1}]*4)
            self.assertEqual(fn.call_count,1)
            work('y')
            page.write_text('b');work('y')
            os.environ['QC_TRIO_LAUNCH']='second';work('y')
            self.assertEqual(fn.call_count,4)
    def test_same_score_path(self):
        import kline.scoring.formal_reward as formal_reward
        with patch('kline.scoring.formal_reward.score_impact',return_value='graded') as grade,patch('experiments.qc.impact.inspect') as browser:
            self.assertEqual(formal_reward.finalize({},'p','q','root',None,prepared_impact={'x':2}),'graded')
            self.assertEqual(grade.call_args[0][1],{'x':2})
            browser.assert_not_called()
