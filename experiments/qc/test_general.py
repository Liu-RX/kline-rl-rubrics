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
