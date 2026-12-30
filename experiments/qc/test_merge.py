from .range_evidence import sequence,span,range_frames
from kline.scoring.kline_qc_evidence import DATE_LABEL,clipped_dates
import tempfile,unittest
from pathlib import Path
from kline.scoring.atomic import save

class Range(unittest.TestCase):
    def test_dates(self):
        for label in ['08/01(四)','08/01（四）','25/07/01','2025-07-01','2025/07','9月']:
            self.assertTrue(DATE_LABEL.fullmatch(label))
            self.assertEqual(len(list(clipped_dates([dict(box=[10,0,120,100],texts=[[label,4,80,55,93]])]))),1)
        self.assertFalse(DATE_LABEL.fullmatch('4.29'))
        self.assertFalse(list(clipped_dates([dict(box=[0,0,120,100],texts=[['08/01',0,80,45,93]])])))
    def test_controls(self):
        def seq(s):return list(sequence([dict(card=1,label=t) for t in s]))[0][1]
        self.assertFalse(seq(['全部','全部','近20日']))
        self.assertFalse(seq(['全部']))
        self.assertEqual([s for s,c in seq(['全部','近半年'])],['short','all'])
        self.assertEqual(span('近20个交易日'),20)
    def test_ref(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)
            for status in ['changed','unverified']:
                s=dict(shot='range_0_all',label='全部',status=status)
                h=dict(shot=s['shot'],edge='left',card=1,text='08/01',pixels=5)
                save(f/'ranges.json',dict(states=[s],hints=[h,h]))
                frames=[]
                range_frames(f,frames)
                if status=='changed':
                    self.assertEqual(frames[0]['call']['label'],'全部')
                    self.assertEqual(frames[0]['result']['review_only'],[h])
                else:self.assertFalse(frames)

class DeliveryTest(unittest.TestCase):
    def test_scope(self):
        from .delivery import Delivery
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            for name in ['report.md','notes.xlsx','USER.md','trajectory.jsonl','instructions.html']:
                (d/name).write_text('ok')
            w=Delivery(d,'done')
            self.assertEqual(set(w.index),{'report.md','notes.xlsx','instructions.html'})
            self.assertNotEqual(w.digest,Delivery(d,'other').digest)
            self.assertEqual(w.context()['actor_final'],'done')

class Plans(unittest.TestCase):
    def test_legacy_and_explicit(self):
        from kline.generation.kline_qc_coverage import compile_plan,resolve_plan
        r=dict(items=[dict(id='X',office_index=1,dimension='visual')],atoms=[dict(parent=2,id='A03')])
        default=resolve_plan(r)
        r['evidence_plan']=compile_plan(r['items'])
        self.assertEqual(resolve_plan(r),default)
        self.assertEqual(default['checks'][0]['atoms'],['A03'])
        r['evidence_plan']['checks'][0]['actions'].append('execute')
        with self.assertRaises(ValueError):resolve_plan(r)

class Draw(unittest.TestCase):
    def test_collapse(self):
        from .drawing_evidence import locate
        def series(n,gap,h):
            ops=[]
            for x in range(12,12+n*8,8):
                ops.extend([('stroke',[(x,y) for y in [5,12,12+gap,40]],''),('outline',[(x-2,12),(x+2,12+h)],1)])
            return list(locate(ops,[0,0,300,200]))
        self.assertFalse(series(1,9,1))
        self.assertFalse(series(12,1,1))
        self.assertFalse(series(12,9,9))
        self.assertEqual(series(12,9,1)[0]['suspect'],12)
    def test_dots(self):
        from .drawing_evidence import locate
        self.assertFalse(list(locate([('circle',[(4,10),(16,22)],'')],[0,10,260,300])))
        self.assertTrue(list(locate([('circle',[(4,4),(16,16)],'')],[0,10,260,300])))
    def test_volume(self):
        from .drawing_evidence import locate
        vs=[('rect',[(x,180),(x+4,200)],'') for x in range(10,110,10)]
        for edge in [180,183]:
            ops=vs+[('rect',[(100,165),(104,edge)],'')]
            self.assertEqual(bool(list(locate(ops,[0,0,300,200]))),edge>180)

class Recheck(unittest.TestCase):
    def test_round_budget(self):
        from .directed import collect
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)
            Image.new('RGB',(200,200),'white').save(f/'initial.jpg')
            h=dict(kind='test',region=[80,80,100,100],shot='initial')
            d=dict(visualDelta={s:dict(checks=[dict(hint=h,value=v) for v in [0,.5,1,1,1]]) for s in 'AB'})
            self.assertEqual(len(collect(d,dict(A=f,B=f),f,f/'out')['hints']),2)

class Integration(unittest.TestCase):
    def test_inline_and_batch(self):
        from unittest.mock import patch
        from kline.scoring.formal_reward import finalize,supplement
        d={'v28Spec':{'stage':'A'}}
        with patch('experiments.qc.impact.inspect',return_value={}),patch('kline.scoring.formal_reward.adjudicate',return_value=d),patch('kline.scoring.formal_reward.review_losses',return_value=d),patch('kline.scoring.formal_reward.review_supplement',return_value=d),patch('experiments.qc.merge_live.augment',return_value=d) as ext:
            finalize(d,'page','q',Path('root/impact/k'),None,atoms=[])
            before=finalize(d,'page','q',Path('root/impact/k'),None,atoms=[],supplemental=False)
            supplement(before,'page','q',Path('root/supplemental'),'k',None)
            self.assertEqual(ext.call_count,2)
            self.assertEqual(*ext.call_args_list)

    def test_capture_cache(self):
        from .merge_live import prepare
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp,patch('experiments.qc.range_evidence.capture_ranges') as cap:
            f=Path(tmp)
            page=f/'page.html'
            page.write_text('a')
            def run(q='test',plan=None):return prepare(f,page,q,plan,'A')['token']
            a=run()
            self.assertNotEqual(run('other'),a)
            self.assertNotEqual(run(plan=dict(version=2)),a)
            page.write_text('b')
            self.assertNotEqual(run(),a)

    def test_guard_and_preservation(self):
        from .visual_delta import charge
        from unittest.mock import patch
        for shot in ['initial','drag28']:
            a=dict(id='R1',actual='S2',group=1,review='摘要',why='原图完整证据',value=.5)
            d=dict(ledger=[a],objective=[])
            g=dict(ids=[1],ref=1,rule=1,value=.5,why='新证据')
            with patch('experiments.qc.visual_delta.reprice',side_effect=lambda x:x):
                charge(d,[dict(hint=dict(shot=shot))],[g],[dict(ref=1,rule=1)],'.','C')
            self.assertIn('原图完整证据',a['why'])
            self.assertEqual('新证据' in a['why'],shot!='drag28')
            self.assertEqual('row' in g,shot!='drag28')

class ArchiveScope(unittest.TestCase):
    def test_no_siblings(self):
        from .delivery import Delivery
        for scope in ['workspace','html']:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                for name in ('projects/session.jsonl','workdir/run.log','screening.json','index.json','trajectory.json',scope+'/view.html'):
                    path=root/name
                    path.parent.mkdir(exist_ok=True)
                    path.write_text('fixture')
                w=Delivery(root,'ok')
                self.assertEqual(list(w.index),[scope+'/view.html'])
                self.assertEqual(w.incomplete,scope=='html')
                self.assertIn('error',w.tool(dict(path='trajectory.json')))

class BrowserControls(unittest.TestCase):
    def test_short_history_and_scroll(self):
        from .range_evidence import capture_ranges
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)
            page=f/'range.html'
            page.write_text("""<meta charset=utf-8><div style="height:1060px"></div>
                <main><button onclick="draw(3)">近30日</button><button class="active" onclick="draw(10)">全部</button>
                <canvas width=540 height=250></canvas></main>
                <script>let c=document.querySelector('canvas').getContext('2d');
                function draw(n){c.clearRect(0,0,540,250); c.fillText('2025-07-01',30,240);
                  c.fillText('2025-07-10',400,240);
                  for(let i=0;i<n;i++)c.fillRect(20+i*42,60,10,44)}
                draw(10)</script>""")
            out=capture_ranges(page,f/'switch')
            self.assertEqual([s['status'] for s in out['states']],['changed','changed'])
            self.assertFalse(out['hints'])
            page.write_text(page.read_text().replace('draw(3)','draw(10)'))
            out=capture_ranges(page,f/'equivalent')
            self.assertEqual([s['status'] for s in out['states']],['unverified','unverified'])
            self.assertFalse(out['hints'])

    def test_canvas_transform(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b=pw.chromium.launch()
            p=b.new_page(device_scale_factor=2)
            p.set_content('<body style="margin:0"><canvas width=600 height=400 style="width:300px;height:200px"></canvas><canvas width=300 height=200></canvas></body>')
            p.evaluate('window.__qcDetails=true')
            p.add_script_tag(path=Path(__file__).with_name('paint.js'))
            ops=p.evaluate("""()=>{let c=document.querySelector('canvas').getContext('2d');
              c.scale(2,2);c.strokeRect(10,15,20,45);c.clearRect(0,0,300,200);
              c.translate(4,6);c.strokeRect(10,15,20,45);return window.__qcGeometry()}""")
            b.close()
            self.assertEqual(len(ops[0]),1)
            self.assertEqual(ops[0][0][:2],['outline',[[14,21],[34,66]]])
            self.assertEqual(ops[1],[])

class BatchIdentity(unittest.TestCase):
    def test_skip_only_identical_rules_model_and_input(self):
        from .merge_batch import identity
        from . import eight_run
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)
            path=f/'index.html'
            path.write_text('page')
            jobs={'a':dict(q='a',query='q',fingerprint='one',path=str(path))}
            rules=f/'rules/a.json'
            save(rules,dict(query='q',reward={}))
            key=identity(f,jobs)
            self.assertEqual(key,identity(f,jobs))
            with patch.object(eight_run,'MODEL','other'):
                self.assertNotEqual(key,identity(f,jobs))
            save(rules,dict(query='q',reward=dict(atoms=[dict(id='a',parent=1)])))
            self.assertNotEqual(key,identity(f,jobs))
            save(rules,dict(query='q',reward={}))
            jobs['a']['fingerprint']='two'
            self.assertNotEqual(key,identity(f,jobs))

class BatchIdentity(unittest.TestCase):
    def test_policy_and_evidence_do_not_share_cache(self):
        from unittest.mock import patch
        import os
        from .merge_batch import identity
        with patch.dict(os.environ, KLINE_REWARD_POLICY='B', KLINE_EXTRA_QC='all', KLINE_ROW_QC='all'):
            base=identity(Path('.'),{})
            for key,value in [('KLINE_ROW_QC','off'),('KLINE_EXTRA_QC','visual'),('KLINE_REWARD_POLICY','D'),('QC_STRICT_EXTRA','1'),('QC_COMBINE_ROOTS','1')]:
                with patch.dict(os.environ,{key:value}):
                    self.assertNotEqual(base,identity(Path('.'),{}))
