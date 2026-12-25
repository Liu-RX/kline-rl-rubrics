from .stability import stats,severity,check_partition
from unittest import TestCase

class TestStability(TestCase):
    def test_ties_not_flips(self):
        d=stats({'a__1':[0,.5,1],'a__2':[.5]*3,'b__1':[1]*3})
        self.assertEqual((d['flips'],d['distinct'],d['tied']),(1,1,2))

    def test_cap_respects_weight(self):
        self.assertEqual(severity(.75,.5,.25,0)['visual_cap'],.75)
        self.assertEqual(severity(.75,.5,.25,2)['visual_cap'],.625)
        self.assertEqual(severity(.75,.25,.25,1)['visual_cap'],.75)

    def test_partition(self):
        self.assertEqual(check_partition([[1,3],[2]],3),[[1,3],[2]])
        for invalid in ([[1,1],[2]],[[1],[3]],[[1,2],[]]):
            with self.assertRaises(ValueError):check_partition(invalid,2)
