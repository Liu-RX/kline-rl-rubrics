import unittest
from .generate import CAT,compile_spec
from .review import normalize
from .judge import evaluate
from .tools import compute

class Pipeline(unittest.TestCase):
    def setUp(self):
        self.q='展示标的。核算收益'
        self.d=dict(slots={'目标':'标的'},items=[['M1',[1,2],'核算收益','math','首末收盘',1]],questions=[])
        self.items=compile_spec(self.q,self.d)['items']
        self.log=[dict(id=1,call={'tool':'math'},result={}),
                  dict(id=2,call={'tool':'view'},result={'image':'2.png'}),
                  dict(id=3,call={'tool':'click'},error='timeout')]

    def test_stable(self):
        self.assertEqual(len(CAT),53)
        self.assertEqual(compile_spec(self.q,self.d),compile_spec(self.q,self.d))

    def test_reject(self):
        row=self.d['items'][0]
        for rows in [[row,row],[['M99']+row[1:]], [['M1',[1]]+row[2:]]]:
            with self.assertRaises(ValueError):
                compile_spec(self.q,dict(self.d,items=rows))

    def test_independent_sources(self):
        for refs in [[1],[2],[1,3],[],[5]]:
            with self.assertRaises(ValueError):
                evaluate(self.items,{'1':[1,'why',refs]},self.log,{2})
        r=evaluate(self.items,{'1':[0,'wrong',[1,2]]},self.log,{2})
        self.assertEqual(len(r['failed_gates']),1)
        self.assertEqual(r['dimensions']['math'],0)

    def test_missing(self):
        r=evaluate(self.items,{'1':[None,'missing',[]]},self.log,set())
        self.assertIsNone(r['mean'])
        self.assertEqual(r['coverage'],0)

    def test_visual(self):
        items=[dict(self.items[0],kind='visual',ref='V7')]
        with self.assertRaises(ValueError):
            evaluate(items,{'1':[.5,'why',[2]]},self.log,set())
        self.assertEqual(evaluate(items,{'1':[.5,'why',[2]]},self.log,{2})['mean'],.5)

    def test_drawdown(self):
        rows=[dict(date=str(i),close=str(v)) for i,v in enumerate([2,10,6,12])]
        stats=compute(rows)
        self.assertEqual(float(stats['drawdown_pct']),40)
        self.assertEqual(float(stats['return_pct']),500)
        with self.assertRaises(ValueError):
            compute(rows[::-1])

    def test_read_scope(self):
        rows=normalize([['F8',[1],'预热','read','窗外行情',0],['V2',[1],'浮窗','visual','悬停',0]])
        self.assertEqual([r[3] for r in rows],['read','action','visual'])

    def test_disagreement(self):
        from .judge import adjudicate
        a=evaluate(self.items,{'1':[0,'wrong',[1,2]]},self.log,{2})
        b=evaluate(self.items,{'1':[1,'right',[1,2]]},self.log,{2})
        self.assertIsNone(adjudicate(a,b)['mean'])
        self.assertEqual(adjudicate(b,b)['mean'],1)

    def test_aggregate_scope(self):
        from .finalize import refine
        row=['V2',[1],'悬停','action','实测',0]
        spec=compile_spec(self.q+'周线',dict(self.d,items=self.d['items']+[row]))
        result=refine(spec,dict(core=[1],actions=[]))
        self.assertNotIn('首末交易日',result['items'][1]['statement'])

    def test_same_rule_different_action(self):
        from .finalize import refine
        row=['V3',[1],'改变范围','action','实测',0]
        spec=compile_spec(self.q,dict(self.d,items=self.d['items']+[row]))
        result=refine(spec,dict(core=[1],actions=[[1,'放大','视窗'],[[1],'平移','视窗']]))
        self.assertEqual(len(result['items']),3)
