"""Offline, hash-verified same-directory static dependencies. Never fetch arbitrary URLs."""
import json
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import urlsplit,unquote
from .jinrong import BASE,sha,stream,save


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.names=set()

    def handle_starttag(self,tag,attrs):
        field={'script':'src','link':'href','img':'src'}.get(tag)
        if not field:
            return
        url=urlsplit(dict(attrs).get(field) or '')
        name=unquote(url.path).removeprefix('./')
        if (not url.netloc and not url.scheme and PurePosixPath(name).name==name
                and name.lower().endswith(('.js','.css','.png','.jpg','.webp'))):
            self.names.add(name)


def acquire():
    for case in json.loads((BASE/'queries.json').read_text()):
        dest=BASE/'blind'/case['id']
        assets=Assets()
        assets.feed((dest/'page.html').read_text())
        if not assets.names:
            continue
        home=next(f.parent for f in (BASE/'private').glob('*/query.txt')
                  if f.read_text().strip()==case['query'])
        manifest=json.loads((home/'manifest.json').read_text())
        page,=[r for r in manifest if r['exported_path'].lower().endswith(('.html','.htm'))]
        parent=PurePosixPath(page['source_path']).parent
        local={}
        for r in manifest:
            f=PurePosixPath(r['source_path'])
            src=r['exported_path']
            if f.parent!=parent or f.name not in assets.names or r['bytes']>8000000:
                continue
            if '..' in src.split('/') or not src.startswith('samples/'+home.name+'/artifacts/'):
                raise ValueError('invalid asset')
            target=dest/'assets'/f.name
            stream({src:target})
            checksum=sha(target.read_bytes())
            if checksum!=r['sha256']:
                raise ValueError('asset mismatch')
            local[f.name]=checksum
        save(dest/'assets.json',local)
        print(case['id'],local.keys())


if __name__=='__main__':
    acquire()
