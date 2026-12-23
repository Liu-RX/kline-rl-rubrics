"""Project only explicitly identified daily bars from tool returns, never raw prompts or agent QC."""
import json,re
from decimal import Decimal,InvalidOperation
from .jinrong import BASE,save,sha

# The common qfqday response uses O,C,H,L order. A truncated tail is not a full series.
HEADER=re.compile(r'"(?:sh|sz)(\d{6})"\s*:\s*\{\s*"qfqday"\s*:\s*\[')
BAR=re.compile(r'\[\s*"(\d{4}-\d{2}-\d{2})"'+r'\s*,\s*"([\d.]+)"'*4)


def project(events):
    calls={}
    matches=[]
    for event in events:
        p=event['payload']
        if event['type']=='tool_call':
            calls[p.get('call_id')]=event['seq']
        if event['type']!='tool_result' or not p.get('call_id') or p['call_id'] not in calls:
            continue
        body=p.get('content','')
        if not isinstance(body,str):
            continue
        for header in HEADER.finditer(body):
            match=BAR.match(body,header.end())
            if not match:
                continue
            date,o,c,h,l=match.groups()
            try:
                if not Decimal(l)<=min(Decimal(o),Decimal(c))<=max(Decimal(o),Decimal(c))<=Decimal(h):
                    continue
            except InvalidOperation:
                continue
            matches.append(dict(call=calls[p['call_id']],result=event['seq'],symbol=header[1],
                                date=date,open=o,high=h,low=l,close=c,field='qfqday'))
    return matches


def answer_text(events):
    text=[e['payload']['content'] for e in events if e['type']=='final_answer'][-1]
    text=re.sub(r'https?://[^\s)）>]+','[链接]',text)
    text=re.sub(r'/(?:home|Users|data|mnt)/[^\s`）)]+','[文件]',text)
    if re.search(r'(?i)bearer |api[_-]?key|password|secret|[\w.+-]+@[\w.-]+\.[a-z]+|(?<!\d)1[3-9]\d{9}(?!\d)',text):
        raise ValueError('manual redaction needed')
    return text


def extract():
    for path in (BASE/'private').glob('*/trajectory.jsonl'):
        key='q'+sha((path.parent/'query.txt').read_text().strip().encode())[:12]
        dest=BASE/'blind'/key
        if not (dest/'trace.json').exists():
            continue
        events=[json.loads(line) for line in path.read_text().splitlines()]
        anchors=project(events)
        (dest/'answer.txt').write_text(answer_text(events))
        meta=json.loads((dest/'trace.json').read_text())
        save(dest/'evidence.json',dict(scope='仅工具回显片段，不能独立证明行情真伪或覆盖全部日期',
                                       records=anchors,**meta))
        print(key,len(anchors))


if __name__=='__main__':
    extract()
