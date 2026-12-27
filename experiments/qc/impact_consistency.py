"""Financial cross-checks of visible claims; no external or evaluator-supplied answers."""
import json
import re
from decimal import Decimal as D
from datetime import date
from pathlib import Path

DAY = r'20\d\d-\d\d-\d\d'
NUM = r'[+-]?\d+(?:\.\d+)?'


def quantity(s):
    """Value and one half of the displayed unit, including scale."""
    m = re.fullmatch(r'(' + NUM + r')(万|亿)?(?:元|股|手|%)?', s.replace(',', '').replace(' ', ''))
    if not m:
        return None
    scale = {None: 1, '万': 10000, '亿': 100000000}[m[2]]
    return D(m[1])*scale, D('.5') * scale * D(10)**D(m[1]).as_tuple().exponent


def quotes(sources):
    # Decode literal arrays only. Require a unique dated OHLC series, infer array
    # layout only if ONE ordering satisfies high/low bounds on every row.
    options = set()
    decoder = json.JSONDecoder(parse_float=D)
    for src in sources:
        for match in re.finditer(r'(?:const|let|var)\s+\w+\s*=\s*(?=\[\s*[\[{])', src):
            try:
                a, _ = decoder.raw_decode(src, match.end())
                if len(a) < 3:
                    continue
                if isinstance(a[0], dict):
                    names = [next(k for k in keys if k in a[0]) for keys in
                             [('date','day','d','t'), ('open','o'), ('high','h'), ('low','l'), ('close','c')]]
                    candidates = [names]
                else:
                    candidates = [(0,1,2,3,4), (0,1,3,4,2)]
                for keys in candidates:
                    rows = [(r[keys[0]],*map(lambda key:D(str(r[key])),keys[1:])) for r in a]
                    if not all(isinstance(t,str) and re.fullmatch(DAY,t) and
                               0 < lo <= min(o,c) <= max(o,c) <= hi < 10**10 for t,o,hi,lo,c in rows):
                        continue
                    days = [r[0] for r in rows]
                    if days == sorted(set(days)):
                        options.add(tuple((r[0],r[-1]) for r in rows))
            except (TypeError, ValueError, KeyError, IndexError, ArithmeticError, StopIteration, RecursionError):
                continue
    return list(options.pop()) if len(options)==1 else []


def audit(text, tables, sources):
    text = re.sub(r'\s+', '', text.replace('−','-').replace('％','%'))
    findings, coverage = [], {}
    def issue(code, why, level='S2'):
        if not any(x['code']==code for x in findings):
            findings.append(dict(code=code, level=level, why=why))
    def tested(key):
        coverage[key] = coverage.get(key, 0)+1

    for m in re.finditer(r'(?:上涨(?:天数)?|涨)(\d{1,5})天?[，、·,/]?(?:下跌|跌)(\d{1,5})天?[，、·,/]?平(?:盘)?(\d{1,5})天?[，、·,/]?共(\d{1,5})', text):
        up,down,flat,total = map(int,m.groups())
        tested('counts')
        if up+down+flat!=total and (abs(up+down+flat-total)>1 or re.search('首日以.{0,32}为基准|首日计入|全部计入',text)):
            issue('day_sum',f'涨{up}、跌{down}、平{flat}合计{up+down+flat}，与所列总数{total}不符。')

    for m in re.finditer(r'成交量最大.{0,20}?('+NUM+r'(?:万|亿)?(?:手|股))[（(]('+NUM+r')%(?:vs|相对|较)(?:区间)?日均('+NUM+r'(?:万|亿)?(?:手|股))',text,re.I):
        if m[1][-1] != m[3][-1]:
            continue
        peak,ep=quantity(m[1]);avg,ea=quantity(m[3]);diff,ed=quantity(m[2])
        if avg<=ea or peak<=ep:
            continue
        tested('volume')
        low=100*((peak-ep)/(avg+ea)-1)
        high=100*((peak+ep)/(avg-ea)-1)
        if diff+ed<low or diff-ed>high:
            issue('peak_volume',f'峰值{m[1]}，日均{m[3]}，计入显示舍入后增幅应为{low:.2f}%至{high:.2f}%，页面为{diff}%。')

    series = quotes(sources) if re.search('收盘日|金叉|死叉',text) else []
    for m in re.finditer('('+DAY+r').{0,12}年内最([低高])收盘日',text):
        year=[r for r in series if r[0][:4]==m[1][:4]]
        if m[1] not in dict(year) or not year or year[0][0][5:7]!='01':
            continue
        target=(min if m[2]=='低' else max)(year,key=lambda r:r[1])
        tested('close_extreme')
        if target[1]!=dict(year)[m[1]]:
            issue('close_extreme',f'页面称{m[1]}为年内最{m[2]}收盘日，但当日收盘{dict(year)[m[1]]}，内嵌序列{target[0]}收盘{target[1]}。')

    for table in tables:
        if len(table)<2:
            continue
        header = [re.sub(r'\s+', '',x) for x in table[0]]
        data = [r for r in table[1:] if len(r)==len(header)]
        if not data:
            continue
        ix = {x:i for i,x in enumerate(header)}
        if {'投入本金','现金分红','总盈亏'} <= ix.keys() or {'投入本金','现金分红*','总盈亏'} <= ix.keys():
            value = next((j for j,x in enumerate(header) if x.startswith('期末市值')),None)
            if value is not None and not any(re.search('费用|手续费|税费|余额',x) for x in header):
                for row in data:
                    fields=[quantity(row[j]) for j in (ix['投入本金'],value,ix.get('现金分红',ix.get('现金分红*')),ix['总盈亏'])]
                    if not all(fields):
                        continue
                    a,b,c,d=[x[0] for x in fields]
                    tested('profit')
                    if abs(b+c-a-d)>sum(x[1] for x in fields):
                        issue('profit_identity',f'{row[0][:24]}期末市值{b}+分红{c}−本金{a}={b+c-a}，与总盈亏{d}不符。','S1')
            starts = [re.search(DAY,row[0]) for row in data if '一次性买入' in row[0]]
            end = re.search('除息日[：:]?('+DAY+').{0,35}均超(?:过)?[1一]年',text)
            if end and len(starts)==1 and starts[0]:
                try:
                    elapsed=(date.fromisoformat(end[1])-date.fromisoformat(starts[0][0])).days
                except ValueError:
                    continue
                tested('holding')
                if 0<=elapsed<365:
                    issue('holding_period',f'一次性买入{starts[0][0]}到除息日{end[1]}仅{elapsed}天，与持股均超一年矛盾。未据此推断税额。')
        if not {'买入日','买入价','卖出日','卖出价'} <= ix.keys():
            continue
        trades=[]
        for row in data:
            a,b,c,d=(row[ix[x]].strip() for x in ('买入日','买入价','卖出日','卖出价'))
            if all(re.fullmatch(DAY,t) for t in (a,c)) and quantity(b) and quantity(d):
                trades.append((a,quantity(b)[0],c,quantity(d)[0]))
        if not trades:
            continue
        summary=re.findall(r'(\d+)笔(?:完整|已平仓)?交易[：:,，]?(\d+)(?:赚|胜|盈利)[，、,]?(\d+)(?:亏|负|亏损)[，,、]?胜率('+NUM+r')%',text)
        if len(summary)==1 and int(summary[0][0])==len(trades) and not re.search('不亏算赢|含平局|非负算胜',text):
            _,win,loss,pct=summary[0]
            returns=next((ix[t] for t in ('单笔收益','收益率','单笔收益率') if t in ix),None)
            if returns is not None and len(data)==len(trades) and all(quantity(row[returns]) and '%' in row[returns] for row in data):
                returns=[quantity(row[returns])[0] for row in data]
                wins=sum(r>0 for r in returns)
                losses=sum(r<0 for r in returns)
                if all(r!=0 or b==d for (_,b,_,d),r in zip(trades,returns)):
                    tested('wins')
                    if (wins,losses)!=(int(win),int(loss)) or abs(D(pct)-100*D(wins)/len(trades))>quantity(pct)[1]:
                        issue('trade_wins',f'{len(trades)}笔明细为{wins}赚{losses}亏{len(trades)-wins-losses}平，严格胜率{100*wins/len(trades):.2f}%，页面{win}赚{loss}亏、{pct}%。','S1')

        windows=set(re.findall(r'MA(\d{1,3})[/、和]MA(\d{1,3})金叉',text,re.I))
        if not series or len(windows)!=1 or not re.search('金叉次(?:交易)?日收盘买入',text):
            continue
        short,long=map(int,windows.pop())
        if not 0<short<long<len(series):
            continue
        prices=[r[1] for r in series]
        dates=[r[0] for r in series]
        def gap(t):
            return sum(prices[t+1-short:t+1])*long-sum(prices[t+1-long:t+1])*short
        mismatches=[]
        for day,price,_,_ in trades:
            if day not in dates:
                continue
            j=dates.index(day)
            if j<long+1 or j+1>=len(prices):
                continue
            tested('next_close')
            if gap(j-1)<0<gap(j) and price==prices[j] and price!=prices[j+1]:
                mismatches.append(f'{day}金叉，明细当日按{price}买入，下一交易日{dates[j+1]}收盘为{prices[j+1]}')
        if len(mismatches)>=2:
            issue('signal_timing',f'声明MA{short}/MA{long}金叉次日收盘买入，{len(mismatches)}笔按当日收盘成交。'+mismatches[0],'S1')
    return dict(findings=findings,coverage=coverage)


def check(page,query,dest):
    data=page.evaluate("""()=>({
      text:document.body.innerText.slice(0,150000),
      tables:[...document.querySelectorAll('table')].filter(t=>t.getClientRects().length).slice(0,40)
        .map(t=>[...t.rows].filter(r=>r.getClientRects().length).slice(0,1000).map(r=>[...r.cells].map(c=>c.innerText.slice(0,500)))),
      sources:[...document.scripts].filter(t=>!t.src).slice(0,60).map(t=>t.textContent.slice(0,2000000))
    })""")
    result=audit(**data)
    if dest is not None:
        dest=Path(dest)
        dest.mkdir(exist_ok=True,parents=True)
        (dest/'consistency.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    return result
