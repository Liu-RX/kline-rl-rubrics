from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import os
import time

from kline.scoring.atomic import save, read
from .batch_schedule import schedule, PRODUCERS


def runner(out, stage, browser, models, token, model, effort):
    if model == 'fail' and stage == 'C':
        raise SystemExit(2)
    with models:
        with browser:
            with (out/('occupied-'+token)).open('x'):
                time.sleep(.01)
            (out/('occupied-'+token)).unlink()
    if stage == 'review':
        while (out/'reviewing').exists():
            time.sleep(.02)
        for item in PRODUCERS['reviewing']:
            assert (out/item).read_text() == token
        save(out/'reviewed/results/k.json', dict(score=1))
    (out/stage).write_text(token)


class Schedule(TestCase):
    def test_process_budget_and_restart(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, QC_BROWSER_SLOTS='1', QC_MODEL_SLOTS='2'):
            out = Path(tmp)
            save(out/'pages.json', {'k': {}})
            with self.assertRaisesRegex(RuntimeError, 'C failed'):
                schedule(out, 'fail', 'high', runner)
            self.assertFalse(any((out/p).exists() for p in PRODUCERS))
            schedule(out, 'ok', 'high', runner)
            self.assertEqual(read(out/'reviewed/results/k.json')['score'], 1)
            self.assertFalse(any((out/p).exists() for p in PRODUCERS))

    def test_complete_agents_do_not_start_chromium(self):
        from . import eight_run
        with TemporaryDirectory() as tmp, patch.object(eight_run, 'OUT', Path(tmp)), \
                patch.object(eight_run.api, 'ui') as ui:
            save(Path(tmp)/'pages.json', {'k': {}})
            save(Path(tmp)/'initial/k.json', {})
            eight_run.agents()
            ui.submit.assert_not_called()
