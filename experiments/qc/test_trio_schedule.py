"""Offline regression tests for concurrent resumes and partial failures."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

from kline.scoring.atomic import read, save
from . import eight_run, impact, supplemental
from .trio_lock import exclusive


class Scheduling(unittest.TestCase):
    def test_bad_answer_retries_only_the_failed_request(self):
        ask = Mock(side_effect=['evidence', ValueError('truncated'),
                                json.JSONDecodeError('bad', '', 0), 'done'])
        def review(request):
            return request('first'), request('second')
        self.assertEqual(supplemental._review_with_retries('k', review, ask),
                         ('evidence', 'done'))
        self.assertEqual(ask.call_args_list, [call('first')] + [call('second')] * 3)

    def test_retry_budget_is_shared(self):
        ask = Mock(side_effect=[KeyError('schema'), ValueError('truncated'),
                                ValueError('empty model response')])
        with self.assertRaisesRegex(ValueError, 'empty model response'):
            supplemental._review_with_retries('k', lambda request: request('x'), ask)
        self.assertEqual(ask.call_count, 3)

    def test_resume_and_failure_isolation(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            dest = out / 'reviewed/results'
            save(out / 'pages.json', {k: dict(path=k, query=k) for k in ('old','bad','ready')})
            save(dest / 'old.json', dict(score=1))
            old = (dest / 'old.json').stat()
            for k in ('bad','ready'):
                save(out / 'final/results' / (k+'.json'), {})
                for arm in 'BC':
                    save(out / 'supplemental' / arm / k / 'verdict.json', {})
            def judge(base, path, query, root, key, ask):
                if key == 'bad':
                    raise ValueError('bad input')
                self.assertEqual(key, 'ready')
                return dict(score=.75)
            with patch.dict(os.environ, QC_REVIEW_WORKERS='2'), \
                 patch.object(eight_run, 'OUT'), patch.object(eight_run, 'configure'), \
                 patch('kline.scoring.formal_reward.supplement', side_effect=judge) as mock:
                with self.assertRaisesRegex(ValueError, 'bad input'):
                    supplemental.review_all(out)
                self.assertEqual(mock.call_count, 4)
                self.assertFalse((dest / 'bad.json').exists())
                self.assertEqual(read(dest / 'ready.json')['score'], .75)
                self.assertEqual((dest / 'old.json').stat().st_ino, old.st_ino)

    def test_duplicate_stage_is_locked_but_other_stages_are_free(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            with exclusive(d,'review'), exclusive(d,'final'):
                with (d / '.review.lock').open('a') as other:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with exclusive(d,'review'):
                pass

    def test_saved_frame_review_releases_browser_slot(self):
        from threading import BoundedSemaphore
        slots = BoundedSemaphore(1)
        def check(*args):
            self.assertTrue(slots.acquire(blocking=False))
            slots.release()
        with TemporaryDirectory() as tmp, patch('experiments.qc.browser_budget.slots', slots), \
             patch.object(impact, 'sync_playwright', side_effect=RuntimeError('offline')), \
             patch.object(impact, 'finish_measurements', side_effect=check) as finish:
            self.assertIn('error', impact.inspect('test','query',tmp))
            finish.assert_called_once()

    def test_both_batches_start_before_either_completes(self):
        script = Path(__file__).with_name('trio.sh').resolve()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root/'evaluation/v2/qc/crossover/trio200'
            for group in ('blind', 'base'):
                (run/group/'B').mkdir(parents=True)
            fake = root/'.venv/bin/python'
            fake.parent.mkdir(parents=True)
            fake.write_text("""#!/bin/bash
set -eu
if [ "$6" = review ]; then
    touch "$4.ready"
    for i in {1..100}; do
        if [ -f base.ready ] && [ -f blind.ready ]; then
            echo "$QC_REVIEW_WORKERS" > "$4.ok"
            exit 0
        fi
        sleep .02
    done
    exit 1
fi
if [ "$6" = check ]; then test -f "$4.ok"; fi
""")
            fake.chmod(0o700)
            subprocess.run(['bash', str(script), 'both'], cwd=root, check=True,
                           timeout=12, env=dict(os.environ, QC_REVIEW_WORKERS='31'))
            for group in ('base','blind'):
                self.assertEqual((root/(group+'.ok')).read_text().strip(),'31')
                for flag in ('reviewing', 'auditing'):
                    self.assertFalse((run/group/'B'/flag).exists())
