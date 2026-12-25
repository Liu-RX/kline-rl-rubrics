import unittest
from .display_report import audit,FIELDS
from .display_style import counterevidence
import json

class TestDisplay(unittest.TestCase):
    def test_fill_tag_is_not_sufficient(self):
        row=dict.fromkeys(FIELDS,'pass')
        row.update(candle_render='fail_fill', artifact=json.dumps({'candle_render_note':'成交量柱与蜡烛颜色不一致，成交量柱成灰色'}))
        self.assertEqual(audit(row)[1],['灰色量柱'])

    def test_style(self):
        for c in ('#3b2020','rgba(214,69,69,0.12)'):
            self.assertTrue(counterevidence([(c,'#df1010')]*3,'红色为空心'))
        for c in ('#ffffff','transparent','rgba(214,69,69,0)','#fffdf9'):
            self.assertFalse(counterevidence([(c,'#df1010')]*3,'红色为空心'))
        self.assertFalse(counterevidence([('#3b2020','#df1010')]*3,'绿烛空心'))
