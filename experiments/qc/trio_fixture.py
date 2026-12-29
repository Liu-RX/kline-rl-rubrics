"""Browser regression fixtures on earlier pages. Never feed variant pages into the judge."""
from .next100_prepare import D,read,save,sha
from pathlib import Path
import re
SLOT=re.compile(r'Math\.floor\((\((?:m[xX]|sx|px|xr|x)\s*-\s*[\w.]+\)\s*/\s*\w+)\)')
def variants(html):
    m=list(SLOT.finditer(html))
    if len(m)!=1:return {}
    hit=m[0]
    def replace(expr):
        return html[:hit.start()]+expr+html[hit.end():]
    x=hit[1]
    fixed=replace('Math.floor(('+x+') + 0)')
    return dict(original=html,split=replace('Math.round('+x+')'),
                shifted=replace('('+hit[0]+' + 1)'),repaired=fixed)
def build():
    root=D.parent/'trio200/dev'
    manifest={}
    for k,p in read(D/'pages.json').items():
        html=Path(p['path']).read_text()
        batch=variants(html)
        if not batch:continue
        folder=root/k
        folder.mkdir(parents=True,exist_ok=True)
        for mode,text in batch.items():
            path=folder/(mode+'.html')
            path.write_text(text)
            assert sha(path.read_bytes())==sha(text.encode())
        manifest[k]=p['path']
    save(root/'manifest.json',manifest)
    print(len(manifest),'historical pages')
if __name__=='__main__':build()
