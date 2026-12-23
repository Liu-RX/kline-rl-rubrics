"""Require complete paired results, unchanged inputs and accessible offline evidence."""
from .dashboard import build
from .metrics import OUT,QUESTIONS,ARMS,results,load,read
from playwright.sync_api import sync_playwright


def verify():
    build()
    runs,refs=results()
    assert all(len(v)==25 for v in runs.values())
    assert len(refs)==169
    assert len(load(OUT/'repeats.json'))==5
    expected=0
    for k in runs['A']:
        hashes=load(OUT/'B'/k/'hashes.json')
        buttons=load(OUT/'buttons'/f'{k}.json')
        for a in ARMS[1:]:
            assert load(OUT/a/k/'hashes.json')==hashes
            assert len(buttons['arms'][a])==len(buttons['buttons'])
            items=load(OUT/a/k/'criteria.json')['items']
            expected+=sum(i['visual'] for i in items)
            d=runs[a][k]
            assert len(d['rows'])==len(items)
            assert all(r['score'] in ([0,.5,1] if items[r['id']-1]['visual'] else [0,1]) for r in d['rows'])
        if k.endswith('r01'):assert read('R',k)
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        t=b.new_page(offline=True)
        errors=[]
        t.on('pageerror',lambda e:errors.append(str(e)))
        t.goto((OUT/'index.html').as_uri())
        links=[]
        for i,q in enumerate(QUESTIONS):
            t.locator('#scores button').nth(i).click()
            for n in range(5):
                t.locator('#filters button').nth(n).click()
                assert t.locator('article').count()==len(runs['A'][q+'__r0'+str(n+1)]['rows'])
                links.extend(t.locator('a').evaluate_all('els=>els.map(e=>e.getAttribute("href"))'))
        for j in range(6):t.locator('select').select_option(str(j))
        b.close()
        assert not errors,errors
        assert len(set(links))==expected,(len(set(links)),expected)
        for path in links:assert (OUT/path).read_bytes().startswith(b'\x89PNG')
    print(len(runs['A']),'deliveries,',expected,'PNG links,',len(refs),'initial checks')

if __name__=='__main__':verify()
