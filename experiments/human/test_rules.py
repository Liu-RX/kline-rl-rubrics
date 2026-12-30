import unittest
from kline.scoring.atomic import read,ROOT
from kline.generation.generate_kline_rubrics_llm import financial_checks,bind_financial_checks,has_interaction_request,missing_research_criteria

class Knowledge(unittest.TestCase):
    def setUp(self):
        self.cards={c['id']:c for c in read(ROOT/'resources/kline_rubric_knowledge.json')['cards']}

    def test_no_visual_leak(self):
        self.assertFalse(financial_checks('分别判断蜡烛配色与均线颜色',self.cards))
        self.assertFalse(has_interaction_request('请画静态K线'))

    def test_colloquial_actions(self):
        for q in ('指着看开收','能拖一段','鼠标划过蜡烛'):
            self.assertTrue(has_interaction_request(q))

    def test_bind_once(self):
        for q,t in [('区间VWAP','VWAP'),('短周','交易日'),('收益贡献','贡献'),('放量','趋势')]:
            checks=financial_checks(q,self.cards)
            self.assertTrue(checks)
            office=[dict(item='主交付',anchors=''),dict(item=t,anchors='')]
            for _ in range(2):
                bind_financial_checks(q,office,[dict(dimension='result',office_index=1)],checks)
            self.assertEqual(office[0]['anchors'],'')
            for check in checks:self.assertEqual(office[1]['anchors'].count(check['rule']),1)

    def test_missing_analysis(self):
        draft=dict(criteria=[])
        self.assertEqual(len(list(missing_research_criteria('研究量价背离',draft))),1)
        self.assertFalse(list(missing_research_criteria('只看日K线',draft)))
        draft['criteria'].append(dict(item='解释量价背离',dimension='result'))
        self.assertFalse(list(missing_research_criteria('研究量价背离',draft)))
