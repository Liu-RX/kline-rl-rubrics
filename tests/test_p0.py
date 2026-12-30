"""Offline regression tests. Run after p0_publish on the fixed debug set."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from kline.agent.p0_agent import Workspace,OUT,read,AUDIT,queries
from kline.legacy.p0_check import compare
from kline.legacy.p0_actions import observe


class Regression(TestCase):
    def test_isolation(self):
        with TemporaryDirectory() as name:
            root=Path(name)
            (root/'a.csv').write_text('day,value\nabc,2')
            ws=Workspace(root)
            self.assertIn('error',ws.tool(dict(path='../a.csv')))
            self.assertIn('error',ws.tool(dict(path='a.csv:stream')))
            self.assertIn('abc',ws.tool(dict(path='a.csv',find='abc'))['text'])

    def test_dates(self):
        values={'2026-01-02':dict(c=1),'2026-01-05':dict(c=2)}
        a=compare([('2025-12-31',{}),('2026-01-02',dict(c=2)),('2026-01-02',dict(c=1))],values)
        self.assertEqual(a['duplicate'],['2026-01-02'])
        self.assertEqual(a['missing'],['2026-01-05'])
        self.assertEqual(a['mismatches'],1)

    def test_week(self):
        values={day:dict(o=1,h=2,l=1,c=2,v=1) for day in ['2026-02-02','2026-02-06']}
        for tip,errors in [('2026-02-02 周 2026-02-02 ~ 2026-02-06',0),('2026-02-06 ~ 2026-02-06',1)]:
            s=dict(text='',tips=[[.5,[[tip,0]]]])
            self.assertEqual(len(observe('周线',s,values,values)['hover'][0]['diff']),errors)

    def test_workspace_fallback(self):
        if not any((OUT/'market').glob('*.json')):
            self.skipTest("requires local archive OUT/'market'")
        for tid,n in [('kline_05__r04',61),('kline_07__r05',126)]:
            m=read(OUT/'market'/(tid+'.json'))
            self.assertTrue(m['dividends'])
            self.assertFalse(m['borrowed'])
            self.assertEqual(len(m['view']),n)

    def test_fixed_set(self):
        if not any((OUT/'published').glob('*.json')):
            self.skipTest("requires local archive OUT/'published'")
        for q in queries():
            for run in q['runs']:
                tid=run['run_id']
                name=tid+'.json'
                p=read(OUT/'published'/name)
                old=read(AUDIT/'published'/name)
                n=len(p['rules']['objective'])
                self.assertEqual(p['rows'][n:],old['rows'][n-1:])
                self.assertTrue(p['audit']['workspace']['reads'])
                self.assertEqual(len(p['rows']),len(old['rows'])+1)
                if tid=='kline_extra_K04__r03':self.assertEqual(p['rows'][n-1][0],0)
                if tid=='kline_09__r01':self.assertEqual(p['rows'][5][0],0)
                if tid=='kline_extra_K02__r01':self.assertEqual(p['rows'][20][0],0)
                if tid=='kline_extra_K09__r03':self.assertEqual(p['rows'][36][0],0)
                if tid.startswith('kline_08__'):
                    self.assertEqual(sum(s.startswith('2026-') for s in p['audit']['workspace']['states']),11)
