"""Verification-only independent implementation: compare rendered values to raw attachment."""
import csv,re
from decimal import Decimal as D, localcontext, ROUND_HALF_UP
from statistics import mean
from playwright.sync_api import sync_playwright
from .run import OUT,read,save,Path

def verify():
    proof={};(OUT/'proof').mkdir(exist_ok=True)
    labels=read(OUT/'labels.json')
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        p=b.new_page(viewport={'width':1440,'height':900},offline=True)
        for k,page in read(OUT/'pages.json').items():
            if page['q']!='a': continue
            path=Path(page['path'])
            with path.with_name('quotes.csv').open() as file:raw=list(csv.DictReader(file))
            price=lambda r,x:D(r[x])*(D(r['factor'])/D(raw[-1]['factor']))
            prices=[[price(r,x) for x in ('open','high','low','close')] for r in raw]
            closes=[v[-1] for v in prices]
            high=max(range(len(raw)),key=lambda i:prices[i][1])
            draw=max((x-y)*100/x for i,x in enumerate(closes) for y in closes[i:])
            correct=[f'{prices[high][1]:.2f}',raw[high]['date'],f'{100*(closes[-1]-closes[0])/closes[0]:.2f}%',f'{draw:.2f}%',f'{mean(closes[-5:]):.2f}']
            p.goto(path.as_uri())
            cards=p.locator('article b,article small').all_text_contents()
            differences=[f'{name}显示 {y}，应为 {x}' for x,y,name in zip(correct,cards,['最高价','最高日','涨跌幅','最大回撤','MA5']) if x!=y]
            mismatches=[]
            for i,r in enumerate(raw):
                p.locator('svg rect[fill=transparent]').nth(i).hover()
                val=p.locator('#info').inner_text()
                assert val.startswith(r['date'])
                ns=re.findall(r'[0-9.]+',val[10:])
                assert len(ns)==5
                expected=[str(x.quantize(D('.01'), rounding=ROUND_HALF_UP)) for x in prices[i]]+[str(int(float(r['volume_shares'])))]
                mismatch=[f'{z} {a}→{b}' for z,a,b in zip('开高低收量',ns,expected) if a!=b]
                if mismatch:mismatches.append(r['date']+' '+mismatch[0])
            assert len(cards)==5 and bool(mismatches or differences)==(labels[k]['level']!='OK')
            note=f'复核 {len(raw)} 日，{len(mismatches)} 日量价不同。'
            if mismatches:note+='示例（显示→真值）'+mismatches[0]+'。'
            note+='；'.join(differences) or '五项摘要均相符。'
            proof[k]=note
            p.screenshot(path=OUT/'proof'/f'{k}.png')
            print(labels[k]['desc'],note)
        b.close()
    save(OUT/'finance_check.json',proof)
if __name__=='__main__':verify()
