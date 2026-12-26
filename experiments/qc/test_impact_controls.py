"""Offline interaction regressions for chart controls."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from experiments.qc.impact_controls import check


HTML = """<!DOCTYPE html><h1>示例股票（不复权）</h1>
<button>LABEL_A</button><button>LABEL_B</button>
<canvas width="540" height="300"></canvas>
<script>
const g=document.querySelector('canvas').getContext('2d');
const buttons=[...document.querySelectorAll('button')];
buttons.forEach((b,i)=>b.onclick=()=>{
   buttons.forEach(e=>e.setAttribute('aria-pressed',e===b));
   g.clearRect(0,0,540,300);
   g.fillText('2023-03-02',8,290);
   g.fillText('END_DATE',430,290);
   for(let j=0;j<12;j++)g.fillRect(10+38*j,95+j+MOVE,13,15);
   UPDATE_TITLE
});
buttons[0].click();
</script>"""


class ControlsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def run_pair(self, a, b, move='0', end='2023-10-06', update=''):
        page = self.browser.new_page(offline=True)
        self.addCleanup(page.close)
        page.set_content(HTML.replace('LABEL_A',a).replace('LABEL_B',b)
                         .replace('MOVE',move).replace('END_DATE',end)
                         .replace('UPDATE_TITLE',update))
        page.evaluate('() => {window.before = CanvasRenderingContext2D.prototype.fillRect}')
        with TemporaryDirectory() as tmp:
            result = check(page, '', Path(tmp))
            self.assertNotIn('controls_error',result['coverage'])
            self.assertTrue(result['evidence'])
            self.assertTrue(all((Path(tmp)/f).exists() for f in result['evidence']))
        self.assertTrue(page.evaluate('window.before === CanvasRenderingContext2D.prototype.fillRect'))
        return [(x['code'],x['level']) for x in result['findings']]

    def test_unchanged_despite_long_history(self):
        self.assertEqual(self.run_pair('近30日','近90日'), [('range_switch','S1')])

    def test_short_history(self):
        self.assertEqual(self.run_pair('近30日','近90日', end='2023-03-14'), [])

    def test_responsive_range(self):
        self.assertEqual(self.run_pair('近30日','近90日', move='j*i'), [])

    def test_changed_price_stale_heading(self):
        self.assertEqual(self.run_pair('不复权','前复权',move='j*i'), [('adjustment_label','S1')])

    def test_stale_heading_only(self):
        self.assertEqual(self.run_pair('不复权','前复权'), [('adjustment_label','S2')])

    def test_live_heading(self):
        self.assertEqual(self.run_pair('不复权','前复权',move='j*i',
                        update="document.querySelector('h1').textContent=b.textContent"), [])
