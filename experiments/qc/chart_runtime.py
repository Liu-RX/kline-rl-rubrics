"""Fulfil only explicitly supported, pinned browser dependencies from local disk."""
from pathlib import Path
CACHE=Path(__file__).resolve().parents[2]/'evaluation/v2/qc'
VERSIONS={'5.4.3':'echarts-5.4.3.min.js','5.5.0':'echarts.min.js','5.5.1':'echarts-5.5.1.min.js'}
URLS={f'https://cdn.jsdelivr.net/npm/echarts@{v}/dist/echarts.min.js':CACHE/name for v,name in VERSIONS.items()}
def offline(route):
    lib=URLS.get(route.request.url)
    if lib and lib.is_file():return route.fulfill(path=lib,content_type='application/javascript')
    return route.abort()
