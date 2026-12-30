import unittest
from kline.generation.generate_kline_rubrics_llm import has_interaction_request

class Scope(unittest.TestCase):
    def test_operations(self):
        for phrase in ['interactive chart','Hovering a bar','dragging a window','zoom in','鼠标悬停','日K tooltip']:
            self.assertTrue(has_interaction_request(phrase))
        for phrase in ['single HTML page','stock dragnet','weekly candlesticks','静态图表']:
            self.assertFalse(has_interaction_request(phrase))

class Scores(unittest.TestCase):
    def test_normalize_and_dedup(self):
        from .crossover_report import aggregate
        d=['delivery','market','visual','visual']
        r=[[1],[1],[0],[.5]]
        x=aggregate(d,r,[[3,4]])
        self.assertAlmostEqual(x['weighted'],1-7.5/35)
        self.assertAlmostEqual(x['capped'],1-5/35)
        self.assertEqual(x['equal'],.625)
        self.assertEqual(aggregate(d,r,caps=['broken_required_key_operation'])['capped'],.75)
        self.assertEqual(aggregate(d,[[0],[1],[1],[1]])['weighted'],0)
        with self.assertRaises(AssertionError):aggregate(d,r,[[3,4],[3,4]])
