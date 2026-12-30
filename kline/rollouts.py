"""Turn a JSONL batch of final actor workspaces into a self-contained judge input."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.qc.delivery import allowed
from experiments.qc.trio_lock import exclusive
from .scoring.atomic import save

def sha(data):
    return hashlib.sha256(data).hexdigest()


def generation_version():
    from .models import PROFILES
    root = Path(__file__).resolve().parents[1]
    files = sorted((root/'kline/generation').glob('*.py'))
    files += sorted((root/'resources').glob('*.json'))
    files += [root/'experiments/qc/eight_run.py']
    return sha(json.dumps([PROFILES['flash'],[sha(f.read_bytes()) for f in files]]).encode())


def prepare(manifest, cache):
    manifest, cache = manifest.resolve(), cache.resolve()
    records = [json.loads(line) for line in manifest.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    if not records:
        raise ValueError('empty manifest')
    ids, seen, spec = {}, set(), []
    for rec in records:
        uid = rec['id']
        if not isinstance(uid,str) or not uid.strip() or uid in seen:
            raise ValueError('expected unique nonempty string IDs')
        seen.add(uid)
        key = sha(uid.encode())
        ids[key] = uid
        query, answer = rec['query'], rec['answer']
        if not isinstance(query,str) or not query.strip() or not isinstance(answer,str):
            raise ValueError('invalid query or answer')
        src = (manifest.parent/rec['workspace']).resolve(strict=True)
        if not src.is_dir() or cache.is_relative_to(src) or manifest.is_relative_to(src):
            raise ValueError('use a dedicated final workspace outside the manifest and cache')
        entry = Path(rec['html'])
        if entry.is_absolute() or '..' in entry.parts or entry.suffix.lower() not in ('.html','.htm'):
            raise ValueError('html must point to a relative workspace page')
        files = {}
        for p in sorted(src.rglob('*')):
            rel = p.relative_to(src)
            if p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(src) and allowed(rel):
                files[rel.as_posix()] = sha(p.read_bytes())
        if entry.as_posix() not in files:
            raise ValueError('missing or excluded HTML entry')
        spec.append((key,src,entry,query,answer,files))
    token = sha(json.dumps([generation_version(),spec],default=str,ensure_ascii=False).encode())
    dest = cache/token
    with exclusive(cache,token):
        if not dest.exists():
            with TemporaryDirectory(dir=cache) as tmp:
                root = Path(tmp)
                pages = {}
                for key,src,entry,query,answer,files in spec:
                    base = Path('deliveries')/key
                    workspace = base/'files/workspace'
                    for rel,digest in files.items():
                        path = root/workspace/rel
                        path.parent.mkdir(parents=True,exist_ok=True)
                        data = (src/rel).read_bytes()
                        if sha(data)!=digest:
                            raise ValueError('workspace changed during snapshot')
                        path.write_bytes(data)
                    doc = base/'delivery.json'
                    save(root/doc,dict(query=query,answer=answer,files={'workspace/'+p:h for p,h in files.items()}))
                    pages[key] = dict(q=sha(query.encode()),query=query,path=str(dest/workspace/entry),delivery=str(dest/doc))
                save(root/'pages.json',pages)
                root.rename(dest)
    return dest,ids
