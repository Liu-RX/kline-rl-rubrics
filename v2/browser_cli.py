"""Restrict agent-browser to the isolated Playwright tab and a small typed API."""
import json
import os
import re
import subprocess
import uuid
from pathlib import Path

BIN = Path(__file__).resolve().parents[1]/'.browser-cli/node_modules/.bin/agent-browser'
ACTIONS = {'snapshot','diff_snapshot','click_ref','hover_ref','locate_ref'}


class BrowserCLI:
    def __init__(self,profile):
        self.port=(Path(profile)/'DevToolsActivePort').read_text().splitlines()[0]
        self.session='kl'+uuid.uuid4().hex[:14]
        self.active=False
        self.baseline=None

    def invoke(self,*argv):
        self.active=True
        cmd=[str(BIN),'--session',self.session,'--cdp',self.port,'--json',*argv]
        proc=subprocess.run(cmd,capture_output=True,text=True,timeout=15,
                            env=dict(os.environ,NO_PROXY='127.0.0.1,localhost'))
        obj=json.loads(proc.stdout)
        if not obj.get('success'):
            raise ValueError(obj.get('error','agent-browser failed'))
        data=obj['data']
        data.pop('lifecycle',None)
        return data

    def run(self,c,n):
        t=c['tool']
        if t=='snapshot':
            data=self.invoke('snapshot')
            self.baseline=n
        elif t=='diff_snapshot':
            if self.baseline is None:
                raise ValueError('call snapshot first')
            data=self.invoke('diff','snapshot')
            data['baseline']=self.baseline
            self.baseline=None
        else:
            ref=c['ref'].lstrip('@')
            if not re.fullmatch('e[0-9]+',ref):
                raise ValueError('expected @eN')
            cmd={'click_ref':['click'],'hover_ref':['hover'],'locate_ref':['get','box']}[t]
            data=self.invoke(*cmd,'@'+ref)
        data.pop('refs',None)
        for k,v in list(data.items()):
            if isinstance(v,str):
                data[k]=v[:4000]
                if len(v)>4000:
                    data['truncated']=True
        return data

    def close(self):
        if self.active:
            self.invoke('close')
