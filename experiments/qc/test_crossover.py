import unittest
from generate_kline_rubrics_llm import has_interaction_request

class Scope(unittest.TestCase):
    def test_operations(self):
        for phrase in ['interactive chart','Hovering a bar','dragging a window','zoom in','鼠标悬停','日K tooltip']:
            self.assertTrue(has_interaction_request(phrase))
        for phrase in ['single HTML page','stock dragnet','weekly candlesticks','静态图表']:
            self.assertFalse(has_interaction_request(phrase))
