import unittest
from .rulings import assess,transitions
from .recover import hover_errors

class Objective(unittest.TestCase):
    def test_display(self):
        for seen,score in [('0.38',1),('0.384',1),('0.39',0)]:
            self.assertEqual(assess('delta','首日偏差',seen,seen,'0.383546'),score)
        self.assertIsNone(assess('delta','涨跌幅','0.39','0.39','0.383546'))
        self.assertIsNone(assess('delta','首日偏差','10.39','0.39','0.383546'))
        self.assertIsNone(assess('bias_pct','乖离率','1.2','1.2','1.2'))

    def test_week(self):
        def week(n):return dict(weekly=[[8,f'2025-01-02 ~ 2025-01-02 交易日 {n} 天']])
        self.assertIsNone(hover_errors(week(1),[]))
        self.assertTrue(hover_errors(week(3),[]))

    def test_factor(self):
        rows=[dict(date=str(i),factor=v) for i,v in enumerate(['2','2.0','3'])]
        self.assertEqual(transitions(rows),['2'])

    def test_hover(self):
        rows=[dict(date='2025-02-0'+str(i),close='10') for i in (1,2,3)]
        data=dict(daily=[[1,'2025-02-02 涨跌幅 1.00%']]*2)
        self.assertIsNone(hover_errors(data,[dict(rows=rows)]))
        data['daily'].append([3,'2025-02-03 涨跌幅 -1.00%'])
        self.assertTrue(hover_errors(data,[dict(rows=rows)]))
