"""Read-only virtual workspace shared between tools and the offline browser."""
import json,re
from pathlib import Path
from urllib.parse import quote

STATIC={'.js','.mjs','.css','.json','.csv','.png','.jpg','.jpeg','.gif','.svg','.woff','.woff2','.ttf','.webp','.html','.htm'}
SECRET=re.compile(r'(?i)bearer\s+[\w.-]{12,}|(?:password|api[_-]?key|secret|access_token)["\s:=]+[\w./+-]{8,}|[\w.+-]+@[\w.-]+\.[a-z]+')
ORIGIN='https://artifact.invalid/'


class Workspace:
    def __init__(self,root):
        self.root=Path(root).resolve(strict=True)
        self.files={}
        for p in sorted(self.root.rglob('*')):
            rel=p.relative_to(self.root)
            if any(s.startswith('.') or s.lower() in {'sessions','trajectories','trajectory','traces','.ssh'} for s in rel.parts) or not p.is_file() or p.is_symlink():
                continue
            if p.resolve()!=p or p.name.lower() in {'user_profile.json','model_config','serper_config','trajectory.jsonl','trajectory.json','trace.json','session.json','session.jsonl','trace.jsonl'}:
                continue
            self.files[rel.as_posix()]=p
        self.delivered=[]
        if 'delivery.json' in self.files:
            self.delivered=json.loads(self.files['delivery.json'].read_text(encoding='utf-8-sig'))['files']

    def path(self,name):
        if name not in self.files:
            raise ValueError('not in workspace inventory')
        p=self.files[name]
        if p.resolve()!=p:
            raise ValueError('changed path')
        return p

    def index(self):
        return {n:p.stat().st_size for n,p in self.files.items()}

    def url(self,name):
        if self.path(name).suffix.lower() not in {'.html','.htm'}:
            raise ValueError('expected HTML')
        return ORIGIN+quote(name)

    def text(self,name):
        p=self.path(name)
        if p.stat().st_size>12000000 or p.suffix.lower() not in (STATIC-{'.png','.jpg','.jpeg','.gif','.woff','.woff2','.ttf','.webp'})|{'.md','.txt','.py','.ts','.tsv'}:
            raise ValueError('unsupported text file')
        return SECRET.sub('[redacted]',p.read_text(encoding='utf-8-sig'))
