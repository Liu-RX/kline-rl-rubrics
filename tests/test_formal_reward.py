import unittest
from kline.scoring.formal_reward import adjudicate

def base():
    return dict(objectiveTerms=['可用鼠标拖选日期'],objective=[[1,'ok',1]],rules={'I':'交互','C':'遮挡','U':'布局','task':'任务'},
                rows=[[1,'ok',1] for _ in range(4)],visualWeight=1,score=1,visual=1)

def audit(*codes):
    return dict(findings=[dict(code=c,why=c,level='S0' if c in ('brush','empty') else 'S1') for c in codes],
                coverage={'lostSelection':[False,False]})

class Checks(unittest.TestCase):
    def test_severity(self):
        r=adjudicate(base(),audit('brush'))
        self.assertEqual((r['severity'],r['score']),('S1',.5))
        self.assertEqual(adjudicate(base(),audit('empty'))['severity'],'S0')
        a=audit('overlay')
        a['findings'][0]['level']='S2'
        self.assertEqual(adjudicate(base(),a)['severity'],'S2')
    def test_review(self):
        r=adjudicate(base(),audit('pan','stale'))
        self.assertEqual(len(r['advisory']),2)
        self.assertEqual(r['score'],1)
    def test_duplicate(self):
        b=base()
        r=adjudicate(b,audit('overlay','overlay'))
        self.assertEqual(r['score'],.875)
        self.assertEqual(len(r['confirmed']),1)
        self.assertEqual(b,base())
        with self.assertRaises(ValueError):adjudicate(r,audit('overlay'))
