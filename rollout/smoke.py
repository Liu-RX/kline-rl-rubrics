"""Offline image preflight on a disposable copy of one local delivery."""
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright


def main():
    root=Path('/app')
    entry=json.loads((root/'delivery.json').read_text())['files']
    html=next((root/p).resolve() for p in entry if p.lower().endswith(('.htm','.html')))
    if root not in html.parents:raise ValueError('outside submission')
    config=Path('/tmp/rc-browser.json')
    config.write_text('{"components":["browser"]}')
    call=dict(name='browser_inspect',arguments=dict(path=str(html),width=1440,height=900))
    requests=[dict(jsonrpc='2.0',id=1,method='initialize',params={}),
              dict(jsonrpc='2.0',id=2,method='tools/list',params={}),
              dict(jsonrpc='2.0',id=3,method='tools/call',params=call)]
    output=subprocess.check_output(['python','/opt/rollcraft/actor.py','mcp',str(config)],
             input=''.join(json.dumps(r)+'\n' for r in requests),text=True,timeout=90)
    init,tools,result=[json.loads(line)['result'] for line in output.splitlines()]
    assert any(t['name']=='browser_inspect' for t in tools['tools'])
    if result.get('isError'):raise ValueError(result['content'][0]['text'][:240])
    page=json.loads(result['content'][0]['text'])
    assert Path(page['screenshot']).read_bytes().startswith(b'\x89PNG')
    with sync_playwright() as pw, TemporaryDirectory() as tmp:
        ctx=pw.chromium.launch_persistent_context(tmp,headless=True,args=['--no-sandbox','--remote-debugging-port=0'])
        tab=ctx.pages[0]
        tab.goto(html.as_uri())
        port=(Path(tmp)/'DevToolsActivePort').read_text().splitlines()[0]
        cmd=['agent-browser','--cdp',port,'--json','snapshot','-i']
        snap=json.loads(subprocess.check_output(cmd,timeout=40))
        assert snap['success'] and tab.title()==page['title']
        rect=tab.locator('canvas,svg').evaluate_all('els=>els.map(e=>e.getBoundingClientRect().toJSON()).sort((a,b)=>b.width*b.height-a.width*a.height)[0]')
        if rect:
            x=rect['x']+rect['width']*.4
            y=rect['y']+rect['height']*.45
            tab.mouse.move(x,y)
            tab.wait_for_timeout(350)
            tab.screenshot(path='/app/hover.png')
            tab.mouse.wheel(0,-320)
            tab.wait_for_timeout(350)
            tab.screenshot(path='/app/wheel.png')
        print(json.dumps(dict(mcp=init['serverInfo']['name'],inspect=call['name'],title=page['title'],
                              errors=len(page['page_errors']),text=len(page['text']),snapshot=snap['success'],
                              controls=tab.locator('button,select,[role=button]').count(),chart=bool(rect)),ensure_ascii=False))
        ctx.close()


if __name__=='__main__':main()
