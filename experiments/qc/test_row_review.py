import os,unittest
from unittest.mock import patch
from .row_review import review
from .row_probe import split_sites
from .row_marker import confirm,locate
class Rows(unittest.TestCase):
    def test_dates(self):
        a=dict(days=['2026-01-01','2026-01-01','2026-01-02'])
        b=dict(days=['2026-01-05','2026-01-06','2026-01-06'])
        self.assertFalse(split_sites([a,a]))
        self.assertTrue(split_sites([a,b]))
    def test_shifts(self):
        a=dict(at=2,hover='2026-01-01',drawn=3,offset=1)
        b=dict(at=6,hover='2026-01-05',drawn=7,offset=1)
        self.assertFalse(confirm([a,a]))
        self.assertFalse(confirm([a,dict(b,offset=-1)]))
        self.assertTrue(confirm([a,b]))
    def test_shapes(self):
        a=(5,2,5,8)
        b=(5,2,5,4)
        self.assertEqual(locate([a,a],[a,b]),1)
        self.assertIsNone(locate([a,a],[b,b]))
        self.assertIsNone(locate([a],[(7,2,5,4)]))
    def test_off(self):
        d={'independent':True}
        with patch.dict(os.environ,KLINE_ROW_QC='off'):
            self.assertIs(review(d,None,None,None,None),d)
