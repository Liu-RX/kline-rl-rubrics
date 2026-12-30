"""Agent contract and replay checks. Run with uv run --with playwright python -m unittest test_agent."""
import unittest
from kline.agent.agent_run import check, tasks, rules_for
from kline.agent.agent_harness import Harness, HOME, read
from kline.agent.agent_publish import groups
from kline.legacy.loop_categories import annotate


class Contract(unittest.TestCase):
    def test_evidence(self):
        log=[dict(id=1,result={'image':'E1.png'}),dict(id=2,result={'text':'data'}),dict(id=3,result={'error':'unavailable'})]
        good={'1':[1,'字段',2],'2':[.5,'局部遮挡',1]}
        self.assertEqual(len(check(good,1,2,log)),2)
        for i,row in [('1',[.5,'a',2]),('2',[1,'a',2]),('1',[0,'a',3]),('2',[1,'',1]),('1',[1,'a',99])]:
            with self.assertRaises(ValueError):check({**good,i:row},1,2,log)

    @unittest.skipUnless((HOME/'published').exists(),'requires local calibration run')
    def test_records(self):
        if not (HOME.parent/'p0/dashboard/data.js').is_file():
            self.skipTest("requires local archive HOME.parent/'p0/dashboard/data.js'")
        qs=groups()
        self.assertEqual(sum(len(q['runs']) for q in qs),65)
        for q in qs:
            q['debugNote']=True
            annotate(q)
            n=len(q['rules']['objective'])
            for r in q['runs']:
                t=r['run_id']
                rec=read(HOME/'published'/(t+'.json'))
                a=rec['agent']
                steps=a['steps']
                self.assertTrue(a['blind'])
                self.assertGreaterEqual(len(a['plans']),2)
                tools={x['call'].get('tool') for x in steps[:a['firstCount']] if not x['error']}
                self.assertLessEqual({'view','read','verify'},tools)
                self.assertEqual(len(rec['rows']),len(q['categories']))
                for i,(score,reason,ref) in enumerate(rec['rows']):
                    self.assertTrue(reason)
                    self.assertIn(score,(0,1) if i<n else (0,.5,1))
                    x=steps[ref-1]
                    self.assertEqual(x['id'],ref)
                    self.assertFalse(x['error'])
                    if i>=n:self.assertTrue(x['image'])
                self.assertAlmostEqual(rec['score'],sum(row[0] for row in rec['rows'])/len(rec['rows']))

    @unittest.skipUnless((HOME/'standalone').exists(),'requires local calibration run')
    def test_critical_cases_without_teacher(self):
        for t,i in [('kline_05__r02',5),('kline_05__r05',5),('kline_05__r01',27),
                    ('kline_extra_K04__r03',25),('kline_04__r01',19),('kline_09__r01',6)]:
            d=read(HOME/'standalone'/(t+'.json'))
            self.assertLess(d['rows'][i-1][0],1,t)

    @unittest.skipUnless((HOME/'published').exists(),'requires local workspace')
    def test_held_tools(self):
        for q in tasks(True):
            self.assertTrue(rules_for(q)['objective'])
            for r in q['runs']:
                h=Harness(r,HOME/'smoke',q)
                self.assertIn('error',h.use({'tool':'read','path':'../user_profile.json'}))
                for tool in ('verify','market','qc','replay'):
                    h.call(dict(tool=tool))
                    self.assertNotIn('error',h.log[-1]['result'])
