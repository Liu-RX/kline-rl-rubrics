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
            d.update(supplemental={},stateReview={},impact={})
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
