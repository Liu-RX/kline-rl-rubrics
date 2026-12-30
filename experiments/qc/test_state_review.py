import unittest
from .goal_probe import paired_boxes
from .state_review import validate,apply
from tests.test_reward_schemes import fixture
from kline.scoring.formal_reward import reprice


class Goals(unittest.TestCase):
    def test_regions(self):
        a=dict(x=50,y=30,w=550,h=240)
        b=dict(a,y=300,h=100)
        self.assertEqual(paired_boxes([a,a,b]),(a,b))
        self.assertEqual(paired_boxes([a,dict(b,x=250)]),(a,None))

    def test_references(self):
        def check(kind,ids):
            issue=dict(kind=kind,level='S1',frames=ids,same='',why='test')
            return validate(dict(checks='x',issues=[issue]),'goals',dict(frames=dict.fromkeys(ids)),{})
        self.assertTrue(check('pair',['price0','volume1'])['held'])
        self.assertTrue(check('pair',['price1','volume1'])['accepted'])
        self.assertTrue(check('reach',['full','slider0'])['held'])
        self.assertTrue(check('reach',['slider1','early','late'])['accepted'])
        self.assertEqual(check('zoom',['scale15','deep'])['accepted'][0]['level'],'S2')

    def test_apply(self):
        d=reprice(fixture('S1'))
        issue=dict(kind='reach',level='S1',frames=['slider1','early','late'],why='test',same='')
        report=dict(accepted=[issue,dict(issue,same='A0')])
        out=apply(d,report,'goals','.')
        self.assertEqual(out['rewardScores']['B'],.8)
        self.assertEqual(d['rewardScores']['B'],.9)
        self.assertEqual(len(out['ledger']),2)
        self.assertIs(apply(out,report,'goals','.'),out)

    def test_xy_zoom(self):
        m=dict(twoAxisZoom=True,frames=dict(deep={},scale5={},scale10={}))
        f=dict(kind='zoom',level='S1',frames=list(m['frames']),why='blank',same='')
        self.assertTrue(validate(dict(checks='xy',issues=[f]),'goals',m,{})['held'])

    def test_frozen_flow(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        from .state_review import run_stage
        from kline.scoring.atomic import save
        from experiments.qc.merge_match import paid
        with TemporaryDirectory() as tmp:
            page=Path(tmp)/'chart.html'
            page.write_text('chart')
            d=reprice(fixture('S1'))
            d['independent']=[]
            def snap(page,folder):
                save(folder/'probe.json',dict(frames=dict(price0={},volume0={})))
                for name in ('price0','volume0'):(folder/(name+'.jpg')).write_bytes(b'x')
            ans=dict(checks='ok',issues=[dict(kind='pair',level='S1',why='不同交易日',
                       frames=['price0','volume0'],same='A0')])
            with patch('experiments.qc.goal_probe.capture',snap):
                r=run_stage(d,lambda *_:ans,'query',tmp,'k',page,'goals')
            self.assertIn('不同交易日',paid(r)['A0'])
            self.assertEqual(r['rewardScores'],d['rewardScores'])
            self.assertEqual(len(r['rootSymptoms']['A0']),2)
            with patch('experiments.qc.risk_frames.select',side_effect=OSError):
                v=run_stage(r,None,'query',tmp,'k',page,'visual')
            self.assertEqual(v['stateReview']['visual']['status'],'unavailable')
            self.assertEqual(v['score'],d['score'])

    def test_duplicate_visual_lead(self):
        m=dict(frames=dict(zoom={}))
        f=dict(kind='clip',level='S2',frames=['zoom'],why='遮挡',same='A0')
        report=validate(dict(checks='ok',issues=[f]),'visual',m,{'A0':'原判'})
        self.assertFalse(report['accepted'])
        self.assertEqual(len(report['held']),1)
        self.assertEqual(apply(reprice(fixture('S1')),report,'visual','.')['rewardScores']['B'],.9)

    def test_risk_frames(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from PIL import Image
        from .risk_frames import select
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            folder=home/'supplemental'
            src=folder/'B/abc'
            src.mkdir(parents=True)
            im=Image.new('RGB',(470,360),'white')
            im.save(src/'zoom.jpg')
            for i in range(3):
                root=home/'visual/probes/abc'
                root.mkdir(parents=True,exist_ok=True)
                im.save(root/f'E{i}.png')
            d={'shots':[dict(id=i,action=dict(tool='click',text=str(i))) for i in range(3)],
               'stateReview':{'goals':{'twoAxisZoom':True}}}
            meta=select(d,folder,'abc',home/'review')
            self.assertEqual(len(meta['frames']),4)
            f=dict(kind='clip',frames=['zoom'],level='S2',why='out',same='')
            self.assertTrue(validate(dict(checks='ok',issues=[f]),'visual',meta,{})['held'])

    def test_final_boundary(self):
        from unittest.mock import patch
        from kline.scoring.formal_reward import finish_review
        with patch('experiments.qc.state_review.run_stage',side_effect=lambda d,*args:d) as stage, \
             patch('experiments.qc.general.protect_pan',side_effect=lambda d,*args:d), \
             patch('experiments.qc.quality.finalize',side_effect=lambda d,*args:d):
            finish_review({},None,'q',None,'k',None)
            self.assertEqual([c.args[-1] for c in stage.call_args_list],['goals','visual'])
