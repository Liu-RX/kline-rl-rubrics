import json
import unittest

from playwright.sync_api import sync_playwright
from .impact_consistency import audit, check


class ConsistencyTest(unittest.TestCase):
    def test_counts_and_volume(self):
        t='首日以昨收为基准。涨3跌2平1共7。成交量最大 4月1日 30万股(+60% vs 日均20万股)'
        self.assertEqual([a['code'] for a in audit(t,[],[])['findings']],['day_sum','peak_volume'])
        self.assertFalse(audit(t.replace('60%','50%').replace('共7','共6'),[],[])['findings'])
        self.assertFalse(audit('涨3跌2平1共7',[],[])['findings'])

    def test_positive_not_flat(self):
        rows=[['买入日','买入价','卖出日','卖出价','单笔收益'],
              ['2021-01-05','8','2021-01-08','8','0%'],
              ['2021-01-12','10','2021-01-13','12','20%']]
        text='2笔交易：1赚0亏，胜率50%'
        self.assertFalse(audit(text,[rows],[])['findings'])
        self.assertEqual(audit(text.replace('50%','100%'),[rows],[])['findings'][0]['code'],'trade_wins')

    def test_browser_and_amounts(self):
        with sync_playwright() as pw:
            b=pw.chromium.launch()
            p=b.new_page(offline=True)
            html="""<table><tr><th>投入本金<th>期末市值<th>现金分红<th>总盈亏
                <tr><td>2万元<td>21,000元<td>200元<td>1,200元</table>"""
            p.set_content(html)
            self.assertEqual(check(p,'',None),dict(coverage=dict(profit=1),findings=[]))
            p.set_content(html.replace('2万元','20,000元').replace('1,200元','500元'))
            self.assertEqual(check(p,'',None)['findings'][0]['code'],'profit_identity')
            b.close()

    def test_execution_lag(self):
        t='MA1/MA2金叉次日收盘买入'
        a=[['2025-04-%02d'%i,c,c+1,c-1,c] for i,c in enumerate([3,4,3,5,4,6,5],1)]
        src=['const series='+json.dumps(a)]
        rows=[['买入日','买入价','卖出日','卖出价'],
              [a[3][0],'5',a[4][0],'4'],[a[5][0],'6',a[6][0],'5']]
        self.assertEqual(audit(t,[rows],src)['findings'][0]['code'],'signal_timing')
        self.assertFalse(audit(t.replace('次日','当日'),[rows],src)['findings'])
        self.assertFalse(audit(t,[rows],[])['findings'])
