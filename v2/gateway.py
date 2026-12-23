import base64, json, time
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def structured_reply(choice,allow_actions=False):
    message=choice['message']
    answer=message.get('content') or ''
    if allow_actions and message.get('tool_calls'):
        calls=[]
        for call in message['tool_calls']:
            fn=call['function']
            name=fn['name']
            if name not in {'center_chart','snapshot','click_ref','hover_ref','locate_ref','diff_snapshot','click_xy',
                            'click','hover','zoom','drag','view','reset','scroll','read','image_file','math','table','list_files','open_page','export'}:
                raise ValueError('unexpected action type')
            args=fn['arguments']
            calls.append(dict(json.loads(args) if isinstance(args,str) else args,tool=name))
        return dict(calls=calls)
    if '{' not in answer or '}' not in answer:
        raise ValueError('no JSON, finish_reason='+str(choice.get('finish_reason')))
    obj=json.loads(answer[answer.index('{'):answer.rindex('}')+1])
    if not isinstance(obj,dict):
        raise ValueError('expected object')
    return obj


def ask(model, prompt, payload, images=(),allow_actions=False):
    config = {}
    for line in (ROOT.parent/'model_config').read_text(encoding='utf-8-sig').splitlines():
        if line.strip() and not line.strip().startswith('#'):
            k,v = line.split('=',1)
            config[k.strip()] = v.strip()
    base = config['model_url'].rstrip('/')
    if not base.endswith('/v1'):
        base += '/v1'
    content = json.dumps(payload, ensure_ascii=False)
    if images:
        content = [dict(type='text', text=content)] + [
            dict(type='image_url', image_url=dict(url='data:image/png;base64,'+
                base64.b64encode(p).decode())) for p in images]
    body = dict(model=model, messages=[dict(role='system',content=prompt),
                                      dict(role='user',content=content)], max_tokens=8192)
    if model.startswith('qwen'):
        body['enable_thinking']=False
    if model.startswith('deepseek'):
        body['thinking']={'type':'disabled'}
    if images and model.startswith('gemini'):
        body['response_format']={'type':'json_object'}
    req = Request(base+'/chat/completions', data=json.dumps(body).encode(),
                  headers={'Content-Type':'application/json'})
    req.add_unredirected_header('Authorization','Bearer '+config['model_key'])
    for attempt in range(3):
        try:
            with build_opener(NoRedirect).open(req,timeout=150) as response:
                data = json.load(response)
            if data['model'] != model and (model,data['model']) != ('deepseek-v4.1-flash','deepseek-flash'):
                raise ValueError('unexpected model '+data['model'])
            obj=structured_reply(data['choices'][0],allow_actions)
            return obj, dict(model=data['model'], usage=data.get('usage'))
        except (OSError,ValueError,KeyError) as e:
            if attempt==2:
                raise
            time.sleep(2**attempt)
