"""Run one remote job. Only a disposable relay token leaves this machine."""
import argparse, hmac, json, secrets, shlex, subprocess, threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request,build_opener
from v2.gateway import NoRedirect,ROOT


def run(host,case,model,batch=False,retry=False):
    config=dict(s.strip().split('=',1) for s in (ROOT.parent/'model_config').read_text(encoding='utf-8-sig').splitlines()
                if s.strip() and not s.lstrip().startswith('#'))
    url=config['model_url'].strip().rstrip('/').removesuffix('/v1')+'/v1/chat/completions'
    token=secrets.token_hex(32)
    calls=0
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            if self.path!='/v1/chat/completions' or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+token):
                return self.send_error(403)
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=64000000:return self.send_error(413)
            data=self.rfile.read(n)
            body=json.loads(data)
            if body.get('model')!=model:return self.send_error(403)
            nonlocal calls
            calls+=1
            if calls>=10:
                note=('已用 '+str(calls)+' 次模型请求。现有证据请立即用于提交全部评分。使用 write 写 /app/result.json，严禁再补查，证据不足给最可能分数标低。若文件已写出直接结束。' if calls>=16 else
                      '已用 '+str(calls)+' 次模型请求。请合并必要操作，最迟第 16 次调用 write 写出 /app/result.json。')
                body['messages'].insert(0,dict(role='system',content=note))
            if 'max_completion_tokens' in body and 'max_tokens' in body:
                body['max_tokens']=min(body['max_tokens'],body.pop('max_completion_tokens'))
            if model.startswith('qwen'):
                for message in body['messages']:
                    if message.get('role')=='developer':message['role']='system'
                body.pop('reasoning_effort',None)
                body['enable_thinking']=False
            data=json.dumps(body,ensure_ascii=False).encode()
            req=Request(url,data,headers={'Content-Type':'application/json'})
            req.add_unredirected_header('Authorization','Bearer '+config['model_key'].strip())
            try:
                reply=build_opener(NoRedirect).open(req,timeout=180)
            except HTTPError as e:
                error=e.read(4096).decode(errors='replace')
                names=[n for n in ('max_tokens','max_completion_tokens','store','reasoning','tool_calls','messages','image_url','exception','schema','thinking','stream_options') if n in error]
                print('upstream status',e.code,names,flush=True)
                return self.send_error(e.code)
            except OSError:
                return self.send_error(502)
            with reply:
                self.send_response(reply.status)
                self.send_header('Content-Type',reply.headers.get('Content-Type','application/json'))
                self.end_headers()
                while chunk:=reply.read1(65536):
                    self.wfile.write(chunk)
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        port=server.server_port
        # Use stdin for the disposable authorization value. No key in arguments or specs.
        destination=shlex.quote(case+'/runs') if batch else 'runs'
        logfile=shlex.quote(case+('/retry.log' if retry else '/job.log')) if batch else 'job.log'
        cmd=f"""cd ~/lrx/finance && sudo -n -u agent -g docker bash -c {shlex.quote(
            'umask 077; read -r ROLLCRAFT_MODEL_KEY; export ROLLCRAFT_MODEL_KEY; export ROLLCRAFT_MODEL_URL=http://127.0.0.1:'+str(port)+
            '; export PATH=$HOME/lrx/finance/host/bin:$PATH; exec rollcraft run '+shlex.quote(case+('/retry.json' if retry else '/spec.json'))+' --runs-dir '+destination+' >'+logfile+' 2>&1')}"""
        try:
            subprocess.run(['ssh','-C','-T','-o','ExitOnForwardFailure=yes','-o','ServerAliveInterval=20',
                         '-R',f'127.0.0.1:{port}:127.0.0.1:{port}',host,cmd],input=(token+'\n').encode(),check=True)
        finally:server.shutdown()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('case')
    p.add_argument('--model',default='qwen4-max')
    p.add_argument('--host',default='ali-codex')
    a=p.parse_args()
    run(a.host,a.case,a.model)
