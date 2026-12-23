import json,unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from .workspace import Workspace
from .tools import Tools
from .series import series,calculate
from .consistency import verify_scope
from .finalize import duplicate


class Delivery(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.home=self.root/'workspace'
        self.home.mkdir()
        self.page=self.home/'one.html'
        self.page.write_text('<div>one</div>')
        self.folder=self.root/'out'
        self.folder.mkdir()
        data=dict(time=['2026-01-02','2026-01-05','2026-01-06','2026-01-07'],
                  thscode='TEST',table=dict(ths_close_price_stock=[100,55,55,49.5],
                  ths_af_stock=[1,2,2,2],ths_vol_stock=[1,2,3,4]))
        (self.home/'market.json').write_text(json.dumps(dict(tables=[data])))

    def test_sources(self):
        (self.home/'link').symlink_to(self.page)
        for n in ('trajectory.jsonl','user_profile.json','.env','model_config'):
            (self.home/n).write_text('hidden')
        ws=Workspace(self.home)
        self.assertEqual(set(ws.index()),{'one.html','market.json'})
        with self.assertRaises(ValueError):
            ws.path('../forbidden')
        data=series(ws)
        q=dict(series=1,start='2026-01-05',basis='factor_end')
        s=calculate(data,q)
        self.assertEqual(s['without_previous']['n_returns'],2)
        full=s['with_previous']
        self.assertEqual(full['n_returns'],3)
        self.assertEqual(float(full['first_pct']),10)
        self.assertEqual(float(full['sample_sd_pct']),10)
        self.assertAlmostEqual(float(full['annualized_pct']['250']),10*250**.5)
        self.assertNotIn('volume',s['first'])
        self.assertEqual(calculate(data,dict(q,volume_unit='lots100'))['last']['volume'],'400')
        self.assertIsNone(calculate(data,dict(series=1))['with_previous'])
        for score in (0,1):
            row=dict(ref='+M',kind='math',statement='年化波动率250',score=score,why='test',evidence=[1])
            verify_scope([row],[dict(id=1,call=dict(tool='math'),result={})],'首日另补','')
            self.assertIsNone(row['score'])

    def test_panels(self):
        row=dict(ref='V2',score=1,why='ok',evidence=[2])
        log=[dict(id=i,call=dict(tool='hover'),result=dict(page='p',errors=e))
             for i,e in [(1,['runtime']),(2,[])]]
        verify_scope([row],log,'','')
        self.assertIsNone(row['score'])
        self.assertFalse(duplicate('指定月份切换计算收益','整段区间计算收益'))
        self.assertFalse(duplicate('切换报价与统计同步','切换报价后显示价差'))

    def test_table(self):
        (self.home/'two.html').write_text('<script src="data.js"></script>')
        (self.home/'data.js').write_text("document.write('<table>'+Array.from({length:33},(_,i)=>'<tr><td>'+i+'</td></tr>').join('')+'</table>')")
        t=Tools(self.page,None,self.folder,self.home)
        self.addCleanup(t.close)
        t.call(dict(tool='open_page',path='two.html'))
        t.call(dict(tool='table',offset=30))
        r=t.log[-1]['result']
        self.assertEqual(r['tables'][0]['total'],33)
        self.assertEqual(r['rows'],['30','31','32'])
        self.assertFalse(r['more'])
        t.call(dict(tool='read',path='../one.html'))
        self.assertIn('error',t.log[-1])

    def test_unsupported_penalties(self):
        rows=[dict(ref=ref,kind='action',why=reason,score=0,evidence=[]) for ref,reason in [
            ('V3','未实测指定滑块'),('F9','主图未渲染'),('V7','无蜡烛轴线'),
            ('F6','未除100'),('M2','底稿另口径')]]
        verify_scope(rows,[],'','')
        self.assertEqual([r['score'] for r in rows],[None,0,None,None,None])

    def test_numeric_refs(self):
        from .judge import evaluate
        item=dict(ref='F1',kind='read',dimension='fetch',gate=False,id='r')
        log=[dict(id=1,call=dict(tool='answer'),result={})]
        row=evaluate([item],{'1':[1,'valid',['1']]},log,set())['rows'][0]
        self.assertEqual(row['evidence'],[1])
        with self.assertRaises(ValueError):
            evaluate([item],{'1':[1,'invalid',[True]]},log,set())

    def test_attachment_is_not_live_evidence(self):
        from .judge import evaluate
        import base64
        (self.home/'chart.png').write_bytes(base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/w8AAgMBApWl9ZsAAAAASUVORK5CYII='))
        t=Tools(self.page,None,self.folder,self.home)
        t.call(dict(tool='image_file',path='chart.png'))
        self.assertEqual((self.folder/t.log[0]['result']['image']).read_bytes(),
                         (self.home/'chart.png').read_bytes())
        item=dict(ref='V7',kind='visual',dimension='viz',gate=False,id='r')
        with self.assertRaises(ValueError):
            evaluate([item],{'1':[1,'no live image',[1]]},t.log,{1})
