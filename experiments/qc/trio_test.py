from playwright.sync_api import sync_playwright
from .next100_prepare import D,read,save
from .row_probe import measure
from concurrent.futures import ThreadPoolExecutor
root=D.parent/'trio200/dev'
def one(k):
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        for mode in ('original','split','shifted','repaired'):
            f=root/k/(mode+'.v2.json')
            if not f.exists():save(f,measure(b,root/k/(mode+'.html')))
            r=read(f)
            print(k,mode,r['n'],len(r['samples']),r['split'])
        b.close()
if __name__=='__main__':
    with ThreadPoolExecutor(2) as pool:list(pool.map(one,read(root/'manifest.json')))

def markers(k):
    from .row_marker import verify,open_page,bodies
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        for mode in ('original','shifted','repaired'):
            r=read(root/k/(mode+'.v2.json'))
            if len(r['samples'])<2:continue
            path=root/k/(mode+'.html')
            p=open_page(b,path)
            bars=bodies(p)
            p.context.close()
            result=verify(b,path,bars,r['samples'])
            save(root/k/(mode+'.mark.json'),result)
            print(k,mode,[t['offset'] for t in result])
        b.close()

def verify_gates():
    from .row_marker import confirm
    from .row_probe import split_sites
    for mode in ('original','split','shifted','repaired'):
        split={f.parent.name for f in root.glob('*/'+mode+'.v2.json') if split_sites(read(f)['samples'])}
        shift={f.parent.name for f in root.glob('*/'+mode+'.mark.json') if confirm(read(f))}
        print(mode,len(split),len(shift))
        assert (len(split)>=3 if mode=='split' else not split)
        assert (len(shift)>=3 if mode=='shifted' else not shift)
