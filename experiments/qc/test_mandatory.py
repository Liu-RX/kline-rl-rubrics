import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from kline.scoring.atomic import save
from kline.legacy.human_qc import ORIGINAL_RULES,probes
from .mandatory import checklist,finish

class MandatoryTest(unittest.TestCase):
    def test_expanded_rules_preserve_categories_and_reject_stale_generation(self):
        rules=checklist(probes('日线图'))
        self.assertEqual(list(rules),list(ORIGINAL_RULES))
        self.assertEqual(checklist(probes('周线图')),rules)
        for key,prev in ORIGINAL_RULES.items():
            self.assertTrue(rules[key].startswith(prev))
        for key,terms in {'C':['最高点','最低点','底色框'],'I':['悬浮框','固定信息栏','不能用主图响应推断副图响应'],
                          'R':['上涨日','下跌日','灰色'],'U':['最高点','最低点','越出绘图区','整体模糊']}.items():
            for term in terms:self.assertIn(term,rules[key])
        with self.assertRaisesRegex(ValueError,'stale'):
            checklist([dict(id=k,check=v) for k,v in ORIGINAL_RULES.items()])

    def test_rule_integrity(self):
        source=probes('')
        for batch in (source[:-1],source+[source[0]],source[:-1]+[source[0]],
                      source[:-1]+[dict(id='U',check='other')]):
            with self.assertRaises(ValueError):checklist(batch)
        self.assertEqual(len(checklist(source[::-1])),8)

    def test_require_every_row_and_review(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            folder=root/'supplement'/'test'
            save(folder/'expanded.json',dict(rows=[[.5,'marker',1],[1,'ok',1]]))
            (folder/'E1.jpg').write_bytes(b'img')
            base=dict(rules={'mark':'text','requirements':'chart'},checks=[],visualWeight=2,
                      objective=[[1,'ok',1]],score=.8,shots=[dict(id=1,action={'tool':'view'},hints=[])])
            calls=[]
            def ask(prompt,payload,imgs):
                calls.append(prompt)
                if 'proposals' in payload:
                    self.assertEqual(len(payload['proposals']),3)
                    return dict(groups=[dict(ids=[1,3],value=.5,ref=1,rule=1,why='same'),
                                        dict(ids=[2],value=1,ref=1,rule=1,why='not visible')])
                rows={str(i):[1,'ok',1] for i in range(1,9)}
                rows['1']=[.5,'marker',1]
                if len(calls)==1:del rows['8']
                return dict(rows=rows,extra=[dict(rule=1,value=.5,why='candidate',ref=1)])
            d=finish(ask,root,'test','query',probes(''),['objective'],base)
            self.assertEqual(len(calls),3)
            self.assertEqual(len(d['mandatory']['rows']),8)
            self.assertAlmostEqual(d['score'],(1+2*8.5/9)/3)
            self.assertEqual(sum(r[0]<1 for r in d['rows']),1)
