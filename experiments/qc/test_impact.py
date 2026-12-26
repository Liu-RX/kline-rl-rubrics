"""Small browser regressions without archived pages or model API calls."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from experiments.qc.impact import inspect
from experiments.qc.impact_finance import reconcile


class ImpactTests(unittest.TestCase):
    def test_pan_bounds(self):
        from .impact import spans
        ref=['2026-8-25','2026-10-22']
        self.assertTrue(spans(ref,['2026-06-01','2026-10-22','2026-08-25']))
        self.assertFalse(spans(ref,['2026-09-01','2026-10-22','2026-09-01']))
        self.assertFalse(spans(ref,['2026-08-25','2026-10-21','2026-08-25']))

    def test_agent_dates(self):
        from .impact_agent import observed
        def step(action,*dates):
            return dict(action=action,state=dict(dates=list(dates)))
        h=[step(['initial'],'26/08/25','26/10/22'),step(['wheel',100,50,-350]),
           step(['drag',100,50,400,50],'2026-06-01')]
        self.assertFalse(observed(h,[])['confirmed'])
        h.append(step(['drag',400,50,100,50],'2026-10-21'))
        self.assertFalse(observed(h,[])['confirmed'])
        h.append(step(['hover',100,50],'2026-10-22'))
        self.assertTrue(observed(h,[])['confirmed'])
        h.append(step(['reset']))
        self.assertFalse(observed(h,[])['confirmed'])

    def test_collapsed(self):
        with TemporaryDirectory() as tmp:
            html=Path(tmp)/'chart.html'
            for left,expected in [(10,[]),(485,['axis'])]:
                html.write_text(f"""<!doctype html><meta charset=utf-8>
                <div style="position:relative">
                <canvas width="600" height="360"></canvas>
                <button style="position:absolute;left:240px;top:6px" onclick="panel.hidden=!panel.hidden">公告列表</button>
                <aside id="panel" hidden style="position:absolute;left:{left}px;top:30px;background:white;width:105px;height:250px">公告</aside></div>
                <script>const ctx=document.querySelector('canvas').getContext('2d');
                for(let i=0;i<6;i++)ctx.fillText((12+i).toFixed(2),550,45+i*40)</script>""")
                result=inspect(html,'展示公告列表',tmp)
                self.assertNotIn('error',result)
                self.assertEqual([f['code'] for f in result['findings']],expected)

    def test_lag(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/'data.csv').write_text('date,open,high,low,close,factor\n2025-02-10,12,12,12,12,1\n2025-02-11,6,6,6,6,2\n')
            query='附件 data.csv 全部日期，当日因子除以末日因子前复权，末日的2日均线'
            for v in [6,3]:
                result={'findings':[]}
                tips={f'2025-02-{day}':f'开 {p} 高 {p} 低 {p} 收 {p}' for day,p in [(10,6),(11,v)]}
                reconcile(path,query,'末日 MA2 6.00',tips,result)
                self.assertEqual(len(result['findings']),int(v!=6))
                if v!=6:
                    self.assertIn('前一交易日因子',result['findings'][0]['why'])


if __name__=='__main__':
    unittest.main()
