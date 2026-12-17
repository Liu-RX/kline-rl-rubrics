import unittest
from trio_report import metrics,compare,merge,collect,BASE
from trio_judge import validate

class Trio(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(merge([1,0,.5],True)[:6],[1,0,.5,0,.5,1])
        self.assertEqual(merge([1,0,1],False)[-2:],[0,1])
        self.assertEqual(merge([1,.5,1],True)[-2:],[1,.5])
        with self.assertRaises(ValueError):
            validate({'scores':[.5],'issues':{'1':'invalid'}},1,1)
        with self.assertRaises(ValueError):
            validate({'scores':[1]},1,2)

    def test_metrics(self):
        m=metrics([(1,1),(.5,0),(1,.5),(.5,1)])
        self.assertEqual([m[k] for k in ('tp','fp','fn','tn')],[1,1,1,1])
        self.assertEqual(m['accuracy'],.5)
        self.assertEqual(m['miss'],.5)
        self.assertIsNone(metrics([(1,1)])['miss'])

    @unittest.skipUnless((BASE/'summary.json').exists(),'local experiment required')
    def test_replay(self):
        qs=collect()
        rows=[x for q in qs for r in q['runs'] for x in r['rows']]
        self.assertEqual(len(rows),2325)
        stats=compare(rows)
        for row in rows:
            self.assertEqual(row['votes'],sum(bool(v) for v in row['reasons']))
        for m in stats:
            self.assertEqual(m['tp']+m['fp']+m['tn']+m['fn'],2325)
        for m in stats[:3]:
            self.assertLessEqual(m['tp'],stats[3]['tp'])
            self.assertLessEqual(m['fp'],stats[3]['fp'])
