import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from kline.__main__ import validate, rewards
from kline.models import service
from kline.rollouts import prepare
from kline.scoring.atomic import save
from kline.scoring.formal_reward import reprice
from tests.test_reward_schemes import fixture


class Cli(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.src = self.root/'rollouts.jsonl'
        self.cache = self.root/'cache'
        self.ws = self.root/'actor'
        self.ws.mkdir()
        (self.ws/'index.html').write_text('<html>page</html>')
        (self.ws/'trajectory.json').write_text('private')
        (self.ws/'model_config').write_text('private')
        self.rec = dict(id='train-01/a',query='画日K',answer='见网页',workspace='actor',html='index.html')

    def snapshot(self,*rows):
        self.src.write_text('\n'.join(map(json.dumps,rows)))
        return prepare(self.src,self.cache)

    def test_reused_query_private_files_and_cache(self):
        rows = self.rec,dict(self.rec,id='train-01/b')
        archive,ids = self.snapshot(*rows)
        pages,queries = validate(archive)
        self.assertEqual(len(queries),1)
        self.assertEqual(list(ids.values()),[r['id'] for r in rows])
        self.assertEqual(len(pages),2)
        self.assertEqual([p.name for p in Path(next(iter(pages.values()))['path']).parent.iterdir()],['index.html'])
        self.assertEqual(self.snapshot(*rows)[0],archive)
        self.assertNotEqual(self.snapshot(self.rec,dict(rows[1],answer='new'))[0],archive)
        (self.ws/'index.html').write_text('changed')
        self.assertNotEqual(self.snapshot(*rows)[0],archive)

    def test_invalid(self):
        for rows in [(self.rec,self.rec),(dict(self.rec,html='../index.html'),),(dict(self.rec,html='absent.html'),)]:
            with self.assertRaises(ValueError):
                self.snapshot(*rows)

    def test_cached_cli_from_other_directory(self):
        from experiments.qc.merge_batch import identity
        from experiments.qc import eight_run
        from experiments.qc.delivery import load
        archive,ids = self.snapshot(self.rec)
        pages,queries = validate(archive)
        k,p = next(iter(pages.items()))
        p['fingerprint'] = load(p).digest
        cfg = self.root/'config'
        cfg.write_text('# dummy\nmodel_url=http://localhost:1/v1\nmodel_key=not=a=key\n')
        with patch.dict(os.environ,KLINE_GEMINI_MODEL_CONFIG=str(cfg),KLINE_V28='ABC',
                        QC_OUTPUT_LIMIT='65536',KLINE_EXTRA_QC='all',KLINE_ROW_QC='all',
                        KLINE_REWARD_POLICY='B'),patch.object(eight_run,'MODEL','gemini-4-neon'), \
                patch.object(eight_run.api,'reasoning_effort','high'):
            self.assertTrue(service('neon').model_base.endswith(':1'))
            save(archive/'rules'/(p['q']+'.json'),dict(query=p['query'],reward=dict(atoms=[dict(id='a',parent=1)])))
            dest=archive/'batches'/identity(archive,pages)
            d=reprice(fixture('S1','S2'),policy='B')
            d.update(supplemental={},stateReview={k:{} for k in ['row','goals','visual']},impact={},visualDelta=dict.fromkeys('ABC'))
            save(dest/'reviewed/results'/(k+'.json'),d)
            env=dict(os.environ,PYTHON=__import__('sys').executable)
            res=subprocess.run([str(Path(__file__).resolve().parents[1]/'evaluate'),str(self.src),
                                '--cache',str(self.cache)],cwd=self.root,env=env,capture_output=True,text=True)
            self.assertEqual(res.returncode,0,res.stderr)
            row,=json.loads(res.stdout)
            self.assertEqual((row['id'],row['reward']),(self.rec['id'],.89))
            d['score']=1
            save(dest/'reviewed/results'/(k+'.json'),d)
            with self.assertRaises(ValueError):
                rewards(dest,pages,'B',ids)

    def test_freeze_across_rollout_batches(self):
        from kline.__main__ import compile_rules
        from types import SimpleNamespace
        from kline.scoring.atomic import read
        run = SimpleNamespace(api=SimpleNamespace())
        generated = []
        def generate(job):
            q,query = job
            path = run.OUT/'rules'/(q+'.json')
            if not path.exists():
                generated.append(q)
                save(path,dict(query=query,example=len(generated)))
        run.generate = generate
        snapshots = []
        for i in (1,2):
            source,_ = self.snapshot(dict(self.rec,id=str(i)))
            _,queries = validate(source)
            compile_rules(run,source,queries,self.root/'frozen')
            snapshots.append(read(next((source/'rules').glob('*.json'))))
        self.assertEqual(len(generated),1)
        self.assertEqual(snapshots[0],snapshots[1])

    def test_offline_assets(self):
        from kline.preflight import Scripts
        from experiments.qc.chart_runtime import URLS
        with patch.dict(URLS,{'https://example.org/a.js':self.root/'absent'}):
            with self.assertRaises(FileNotFoundError):
                Scripts().feed('<script src="https://example.org/a.js"></script>')
        with self.assertRaises(ValueError):
            Scripts().feed('<script src="https://example.org/unpinned.js"></script>')

    def test_incomplete_result_never_yields_a_reward(self):
        dest = self.root
        path = dest/'reviewed/results/a.json'
        d=reprice(fixture('S0'),policy='B')
        d.update(supplemental={},stateReview={},impact={},visualDelta=dict.fromkeys('ABC'))
        save(path,d)
        with self.assertRaises(ValueError):
            rewards(dest,{'a':{}},'B')
        d.update(stateReview={k:{} for k in ('goals','row','visual')},rewardCounts={})
        save(path,d)
        with self.assertRaises(ValueError):
            rewards(dest,{'a':{}},'B')
        self.assertFalse((dest/'rewards.json').exists())

    def test_cold_then_cached_rollouts(self):
        """Exercise manifest to Reward without contacting the model gateway."""
        from experiments.qc import eight_run as run, merge_batch
        from kline.__main__ import evaluate
        from kline.scoring.atomic import read
        cfg = self.root/'cfg'
        cfg.write_text('model_url=http://localhost:1\nmodel_key=unused\n')
        self.src.write_text('\n'.join(json.dumps(dict(self.rec,id=i)) for i in ('a-2','a-1')))
        rubric = dict(atoms=[dict(id='A01',parent=1,dimension='result',item='价格',evidence='数据')],
                      human_review=[{} for _ in range(8)])
        def schedule(dest,model,effort):
            self.assertEqual((model,effort),('gemini-4-neon','high'))
            pages=read(dest/'pages.json')
            self.assertEqual(len(pages),2)
            for k in pages:
                d=reprice(fixture('S1'),policy='B')
                d.update(supplemental={},stateReview={s:{} for s in ('row','goals','visual')},
                         impact={},visualDelta=dict.fromkeys('ABC'))
                save(dest/'reviewed/results'/(k+'.json'),d)
        with patch.dict(os.environ,KLINE_MODEL_CONFIG=str(cfg),KLINE_GEMINI_MODEL_CONFIG=str(cfg)), \
                patch.object(run,'MODEL'),patch.object(run,'OUT'),patch.object(run,'setup'), \
                patch.object(run.api,'reasoning_effort'),patch('kline.preflight.check'), \
                patch.object(run.current,'generate',return_value=({'items':[]},rubric,{})) as generate, \
                patch.object(merge_batch,'schedule',side_effect=schedule) as launch:
            first=evaluate(self.src,'neon','B')
            self.assertEqual([r['id'] for r in first],['a-2','a-1'])
            self.assertEqual([r['reward'] for r in first],[.9,.9])
            self.assertEqual(evaluate(self.src,'neon','B'),first)
            generate.assert_called_once()
            launch.assert_called_once()

    def test_retry_preserves_unsampled_and_valid_reports(self):
        from kline.__main__ import retry_failed_reviews
        root = self.root/'reviewed/results'
        for k,v in [('ok',{}),('nosites',dict(status='unavailable')),('failed',dict(error='ValueError'))]:
            save(root/(k+'.json'),dict(stateReview={'row':v}))
        save(self.root/'rewards.json',[])
        self.assertEqual(retry_failed_reviews(self.root,['ok','nosites','failed']),1)
        self.assertEqual({f.stem for f in root.glob('*.json')},{'ok','nosites'})
        self.assertEqual(len(list(self.root.glob('reviewed/retries/*/failed.json'))),1)
        self.assertFalse((self.root/'rewards.json').exists())

    def test_archive_lock_covers_the_export(self):
        import fcntl
        from kline.__main__ import evaluate
        save(self.root/'pages.json',{})
        def export(*args):
            with (self.root/'.evaluate.lock').open('a') as contender:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(contender,fcntl.LOCK_EX | fcntl.LOCK_NB)
            return ['done']
        with patch('kline.__main__.run_archive',side_effect=export):
            self.assertEqual(evaluate(self.root,'neon','B'),['done'])
        with (self.root/'.evaluate.lock').open('a') as contender:
            fcntl.flock(contender,fcntl.LOCK_EX | fcntl.LOCK_NB)
