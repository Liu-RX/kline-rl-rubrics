"""Check offline dependencies before incurring model charges."""
from html.parser import HTMLParser
from pathlib import Path
import sys


class Scripts(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag != 'script':
            return
        from experiments.qc.chart_runtime import URLS
        url = (dict(attrs).get('src') or '').strip()
        if url.startswith(('https://','http://','//')):
            if url not in URLS:
                raise ValueError('unsupported remote script, supply self-contained HTML')
            if not URLS[url].is_file():
                raise FileNotFoundError(f'missing offline browser asset: {URLS[url]}')


def check(pages):
    if sys.platform != 'darwin':
        raise RuntimeError('Full evaluation requires the macOS Seatbelt sandbox for code checks')
    from playwright.sync_api import sync_playwright
    for p in pages.values():
        parser = Scripts()
        parser.feed(Path(p['path']).read_text(errors='replace'))
        parser.close()
    with sync_playwright() as client:
        client.chromium.launch().close()
