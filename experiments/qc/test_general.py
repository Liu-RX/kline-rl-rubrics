import unittest,tempfile
from pathlib import Path
from .general import review_overlay,visual_finding

class Overlay(unittest.TestCase):
    def test_frames(self):
        m=dict(review=dict(status='candidate'),frames={'fallback0':.2,'fallback1':.7})
        impact=dict(coverage=dict(overlayMeasurement=m))
        with tempfile.TemporaryDirectory() as tmp:
            def run(names):
                def ask(*args):return dict(level='S1',why='遮挡',observations=[dict(frame=s,objects=['量柱'],why='走势缺失') for s in names])
                return review_overlay(ask,tmp,impact)
            self.assertIsNone(visual_finding(run([])))
            from PIL import Image
            for s in ['start',*m['frames']]:Image.new('RGB',(50,50)).save(Path(tmp)/(s+'.jpg'))
            with self.assertRaises(ValueError):run(['fallback0']*2)
            self.assertEqual(visual_finding(run(m['frames']))['level'],'S1')

    def test_same_popup_two_objects(self):
        from .impact import measured_overlay
        samples=[dict(lost=7,candles=6,area=.12,frac=x,row=.5) for x in [.2,.6]]
        check=dict(baseline=dict(lost=20,candles=20),status=dict(lost='measured',candles='measured'))
        self.assertIsNone(measured_overlay(samples[:1],check))
        self.assertEqual(set(measured_overlay(samples,check)['objects']),{'lost','candles'})

class Independent(unittest.TestCase):
    def test_wrong_action(self):
        from kline.scoring.formal_reward import adjudicate
        from tests.test_formal_reward import base,audit
        b=base()
        b['objectiveTerms']=['点击边缘交易日浮窗不截断']
        d=audit('stale')
        d['coverage']['impact_states']={'nearPointer':True}
        r=adjudicate(b,d,independent=True)
        self.assertEqual(r['objective'],b['objective'])
        self.assertEqual(r['independent'][0]['level'],'S2')
        self.assertFalse(r['confirmed'])

    def test_gate(self):
        from .general import guard_gates,charge
        from tests.test_atomic_formal import AtomicFormal
        t=AtomicFormal()
        t.setUp()
        t.a[0]['gate']=True
        t.b['objective'][0][0]=0
        for failed in (False,True):
            r=t.judge([['A01','S0',1,'误报']])
            r['independent']=[]
            guard_gates(r,lambda *_:dict(gateFailed=failed,why='证据',level='S0' if failed else 'S2'),'.')
            from kline.scoring.formal_reward import reprice
            charge(reprice(r),None,r['independent'])
            self.assertEqual(r['cap'],0 if failed else 1)
            if not failed:
                self.assertEqual(r['ledger'][0]['points'],0)
                self.assertEqual(r['ledger'][-1]['id'],'G01')
                self.assertGreater(r['ledger'][-1]['points'],0)

    def test_separate_evidence_same_charge(self):
        from tests.test_atomic_formal import AtomicFormal
        from .general import charge
        t=AtomicFormal();t.setUp()
        def overlay(s):return dict(why=s,code='overlay',level='S1')
        r=charge(t.judge([]),lambda *_:dict(groups=[[1,1],[2,1]]),[overlay('蜡烛'),overlay('量柱')])
        self.assertEqual(r['cap'],.8)
        self.assertEqual(len(r['ledger'][-1]['generalEvidence']),2)
        self.assertEqual(sum(a['points']>0 for a in r['ledger']),1)
        self.assertEqual(r['uncapped'],.875)

    def test_missing_ink(self):
        from .general import lost_pixels
        from PIL import Image
        red=Image.new('RGB',(35,20),'red')
        self.assertEqual(lost_pixels(red,red),(None,0))
        self.assertEqual(lost_pixels(red,Image.new('RGB',red.size,'black'))[1],35)

    def test_recovery_not_upgraded_by_duplicate(self):
        from tests.test_atomic_formal import AtomicFormal
        from .general import charge
        t=AtomicFormal();t.setUp()
        d=charge(t.judge([]),None,[dict(code='stale',why='停留错误移动恢复',level='S2')])
        charge(d,lambda *_:dict(groups=[[1,1]]),[dict(code='supplemental_interaction',why='停留错误',level='S1')])
        self.assertEqual(d['cap'],1)
        self.assertEqual(d['ledger'][-1]['actual'],'S2')

    def test_screen_pair_requires_confirmation(self):
        from .general import pan_loss
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            im=Image.effect_noise((320,240),100)
            for s in ['beforePan','afterPan']:im.save(folder/(s+'.jpg'))
            self.assertEqual(pan_loss(folder,None)['level'],'SKIP')
            Image.new('RGB',im.size).save(folder/'afterPan.jpg')
            for level in ('DROP','S0'):
                self.assertEqual(pan_loss(folder,lambda *_:dict(level=level,why='对照',before='有图',after='对照'))['level'],level)
