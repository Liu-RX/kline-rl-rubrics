"""Use rendered column labels and aligned daily rows, not a text prefix."""
from concurrent.futures import ThreadPoolExecutor
import re
from .trial import BASE,DATA,load,save
from .tools import Tools
from .ledger import D,comparison


def audit(t,plan):
    t.call(dict(tool='view'))
    tables=t.p.locator('table').evaluate_all("""ts=>ts.filter(t=>t.getClientRects().length)
        .map(t=>Array.from(t.rows).slice(0,800).map(r=>Array.from(r.cells).map(c=>c.innerText.trim().slice(0,100))))""")
    result=[]
    for table in tables:
        if not table or '日期' not in table[0]:continue
        head=table[0]
        i=head.index('日期')
        days={r[i][:10]:r for r in table[1:] if len(r)==len(head) and re.match(r'\d{4}-\d\d-\d\d',r[i])}
        if not days:continue
        result.append(dict(header=head,count=len(days),first=min(days),last=max(days)))
        if '收盘' in head:
            result[-1]['first_close']=days[min(days)][head.index('收盘')]
        if '涨跌幅' not in head:continue
        idx=head.index('涨跌幅')
        for meta,data in t.sources.values():
            if meta['symbol'].split('.')[0]!=plan['symbol'].split('.')[0]:continue
            win=[r for r in data if plan['start']<=r['date']<=plan['end']]
            if set(days)!={r['date'] for r in win}:continue
            if len(set(r.get('factor') for r in win))>1:continue
            errors=[]
            n=0
            for a,b in zip(win,win[1:]):
                value=re.sub('[▲▼↑↓ ]','',days[b['date']][idx])
                correct=(D(b['close'])/D(a['close'])-1)*100
                score=comparison('return_pct',correct,value)
                if score is not None:n+=1
                if score==0:
                    errors.append(dict(day=b['date'],previous=a['close'],close=b['close'],display=value,expected=str(correct)))
            result[-1].update(verified=n,errors=errors,source=meta['path'])
    return result


def run(c):
    folder=BASE/'tables'/c['id']
    folder.mkdir(exist_ok=True,parents=True)
    home=DATA/'tasks'/c['id']/'workspace'
    t=Tools(home/c['pages'][0],None,folder,home)
    try:
        report=audit(t,load(BASE/'release'/(c['query_id']+'.json'))['market'])
        save(folder/'facts.json',report)
    finally:
        t.close()


if __name__=='__main__':
    with ThreadPoolExecutor(3) as pool:list(pool.map(run,load(BASE/'cases.json')))
