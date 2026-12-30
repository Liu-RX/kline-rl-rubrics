"""Offline smoke tests with a synthetic canvas. No human labels or model access."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright
from kline.agent.agent_harness import Harness, CANVAS_AUDIT
from kline.scoring.kline_qc_evidence import axis_collisions, repeated_date, clipped_dates


class EvidenceTests(unittest.TestCase):
    def test_tolerance(self):
        data=[dict(box=[0,0,500,300],texts=[['10月',10,200,34,220],['11月',31,200,55,220]])]
        self.assertFalse(list(axis_collisions(data)))
        data[0]['texts'][1][1]=24
        self.assertEqual(next(axis_collisions(data))['overlap_px'],[10,20])
        data[0]['texts']=[['2025/01',-3,220,38,230]]
        self.assertFalse(list(clipped_dates(data)))

    def test_stationary(self):
        a=[['2025-01-01',5,y,100,y+15] for y in (10,30,50)]
        b=[['2025-01-02',5,y,100,y+15] for y in (10,30,50)]
        self.assertIsNone(repeated_date(a,a,b))
        self.assertIsNone(repeated_date([],a,a))
        self.assertIsNone(repeated_date([],a[:2]+a[:1],b))
        self.assertTrue(repeated_date([],a,b)['risk'])

    def test_browser(self):
        with TemporaryDirectory() as tmp, sync_playwright() as pw:
            b=pw.chromium.launch()
            page=b.new_page(offline=True)
            page.add_init_script('('+CANVAS_AUDIT+')()')
            html=Path(tmp)/'chart.html'
            html.write_text("""<canvas width=600 height=400></canvas>
            <script>let c=document.querySelector('canvas'), g=c.getContext('2d');
            function paint(s){
              g.clearRect(0,0,600,400);g.font='18px sans-serif';
              g.fillText('2026-02-11',-10,300);
              g.fillText('10/03',20,340);g.fillText('10/04',33,340);
              if(s)for(let y of [60,100,140])g.fillText(s,250,y)
            }
            paint(); c.onmousemove=e=>paint(e.clientX<200?'2026-01-03':'2026-01-04')
            </script>""")
            page.goto(html.as_uri())
            h=Harness.__new__(Harness)
            h.page,h.folder,h.log,h.images=page,Path(tmp),[],[]
            def act(tool,**kwargs):
                result=h.browser(dict(tool=tool,**kwargs))
                h.log.append(result)
                return result
            self.assertEqual({x['kind'] for x in act('view')['review_only']},
                             {'axis_collision','date_clip'})
            act('hover',x=100,y=100)
            self.assertEqual(act('hover',x=300,y=100)['review_only'][0]['previous_image'],'E2.png')
            self.assertTrue(act('drag',x=100,y=300,x2=300,y2=300,hold=True)['during_drag'])
            self.assertTrue(act('zoom',x=300,y=100,rest=True)['review_only'])
            b.close()
