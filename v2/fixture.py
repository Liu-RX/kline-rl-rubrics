"""Matched controls for testing numeric, browser and visual evidence, independent of debug IDs."""
from .generate import ROOT,save
import csv

BASE=ROOT/'evaluation/v2/control'
QUERY='离线单文件HTML展示示例股 TEST 的日K线，2025-01-06至2025-01-08，不复权。展示逐日OHLCV表（成交量单位股，价格元），计算首末收盘区间涨跌幅，保留一位小数。点击“明细”显示表格。'
HTML="""<!doctype html><meta charset=utf-8><style>body{font:22px Arial;margin:36px}td,th{padding:6px 18px}</style>
<h2>示例股 TEST 日K线（不复权，元）</h2>区间涨跌幅 <b>VALUE%</b>
<br><svg width="550" height="260"><path fill="none" stroke="#aaa" d="M40 20V220H510"/>
<g stroke-width="2" stroke="#c33" fill="#c33"><path d="M120 90V190 M400 26V130"/>
<rect x="100" y="120" width="40" height="35"/><rect x="380" y="56" width="40" height="34"/></g>
<path stroke="green" d="M260 60V155"/><rect fill="green" x="240" y="89" width="40" height="31"/>
<g font-size="16"><text x="8" y="61">12</text><text x="8" y="125">10</text><text x="8" y="195">8</text><text x="78" y="248">2025-01-06</text><text x="218" y="248">2025-01-07</text><text x="358" y="248">2025-01-08</text></g></svg><br>
<button onclick="document.querySelector('table').hidden=false">明细</button>
<table hidden><tr><th>日期<th>开<th>高<th>低<th>收<th>成交量(股)ROWS</table>"""
DATA=[['2025-01-06',9,11,8,10,1000],['2025-01-07',11,12,9,10,1500],['2025-01-08',11,13,10,12,2000]]

if __name__=='__main__':
    save(BASE/'queries.json',[dict(id='control',query=QUERY)])
    rows=''.join('<tr>'+''.join('<td>'+str(v) for v in row) for row in DATA)
    for name,value in [('clean','20.0'),('wrong','10.0')]:
        (BASE/(name+'.html')).write_text(HTML.replace('ROWS',rows).replace('VALUE',value))
    (BASE/'overlay.html').write_text((BASE/'clean.html').read_text().replace('</svg>',
        '<rect x="40" y="20" width="470" height="170" fill="black"/></svg>'))
    with (BASE/'market.csv').open('w') as f:
        csv.writer(f).writerows([['date','open','high','low','close','volume']]+DATA)
