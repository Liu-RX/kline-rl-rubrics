"""Read-only, dated series calculations. Never evaluate artifact JavaScript."""
import json, re, math
from pathlib import Path
from statistics import stdev
from datetime import date
from decimal import Decimal as D
from html.parser import HTMLParser

SOURCE='https://www.sse.com.cn/aboutus/mediacenter/hotandd/c/c_20170519_4313753.shtml'
DAY=r'20\d\d-\d\d-\d\d'
NUMBER=r'[+-]?\d{1,12}(?:\.\d{1,10})?'
FIELDS=(('date','day','d','t','日期'),('open','o','开盘'),('high','h','最高'),
        ('low','l','最低'),('close','c','收盘'))
class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip=0
        self.words=[]
    def handle_starttag(self,t,a):
        if t in ('style','script','template','noscript'):self.skip+=1
    def handle_endtag(self,t):
        if t in ('style','script','template','noscript'):self.skip=max(0,self.skip-1)
    def handle_data(self,value):
        if not self.skip:self.words.append(value)

def arrays(source):
    # Support embedded JSON, nested data fields and unquoted JS property names.
    decoder=json.JSONDecoder()
    pattern=r'''(?:\b(?:const|let|var)\s+|[,{]\s*)["']?(\w{1,60})["']?\s*[:=]\s*(?=\[\s*[\[{])'''
    for i,m in enumerate(re.finditer(pattern,source)):
        if i>=60:break
        try:
            a,_=decoder.raw_decode(source,m.end())
        except (ValueError,RecursionError):
            # Decode only a literal, with a bounded input and no code execution.
            s=source[m.end():m.end()+800000]
            s=re.sub(r'([{,]\s*)([a-zA-Z_]\w*)\s*:',r'\1"\2":',s)
            s=re.sub(r"'([0-9./-]+)'",r'"\1"',s)
            try:a,_=decoder.raw_decode(re.sub(r',\s*([}\]])',r'\1',s))
            except (ValueError,RecursionError):continue
        if isinstance(a,list) and 2<=len(a)<=10000:yield m[1],a

def number(value):
    if not re.fullmatch(NUMBER,str(value)):raise ValueError('invalid numeric value')
    return float(value)

def volume_column(source):
    """Do not guess positional fields. Conflicting schemas are not usable."""
    positions=set()
    for m in re.finditer(r'\[(?:日期|date)[,，]([^\]\n]{1,120})\]',source,re.I):
        for i,label in enumerate(re.split('[,，]',m[1]),1):
            if re.match(r'\s*(?:成交量|volume|vol\b)',label,re.I):positions.add(i)
    for m in re.finditer(r'(?:\bvolume\s*:|\byVol\(|\b(?:vmax|maxvol|mv)\s*=\s*Math.max\(\w+,)\s*\w+\[(\d{1,2})\]',source,re.I):
        positions.add(int(m[1]))
    return next(iter(positions)) if len(positions)==1 else None

def normalize(a,volume_index=None):
    obj=isinstance(a[0],dict)
    if obj:
        keys=[next(k for k in names if k in a[0]) for names in FIELDS]
        layouts=[keys]
    else:layouts=[(0,1,2,3,4),(0,1,3,4,2)]
    options=[]
    for keys in layouts:
        rows=[]
        for entry in a:
            day=entry[keys[0]]
            if not isinstance(day,str) or not re.fullmatch(DAY,day):return
            date.fromisoformat(day)
            o,h,l,c=[number(entry[k]) for k in keys[1:]]
            if not 0<l<=min(o,c)<=max(o,c)<=h:break
            row=dict(date=day,open=o,high=h,low=l,close=c)
            if obj:
                for key,v in entry.items():
                    k=key.lower()
                    if k in ('volume','vol','v','volumehand','成交量'):k='volume'
                    elif re.fullmatch('m[a]?[1-9][0-9]{0,2}',k):k='ma'+k.lstrip('ma')
                    else:continue
                    if v is not None and re.fullmatch(NUMBER,str(v)):row[k]=v
            elif volume_index is not None and 5<=volume_index<len(entry) and re.fullmatch(NUMBER,str(entry[volume_index])):
                row['volume']=entry[volume_index]
            rows.append(row)
        if len(rows)==len(a) and rows not in options:options.append(rows)
    if len(options)!=1:return
    rows=options[0]
    days=[r['date'] for r in rows]
    if days==sorted(set(days)):return rows
    if days==sorted(set(days),reverse=True):return rows[::-1]

def extract(source):
    out={}
    index=volume_column(source)
    for key,a in arrays(source):
        try:rows=normalize(a,index)
        except (ValueError,TypeError,IndexError,KeyError,StopIteration,AttributeError):continue
        if rows and rows not in out.values():
            out[key if key not in out else key+'_'+str(len(out))]=rows
    return out

def calculate(rows,op='summary',field='close',last=None,start=None,end=None,window=20,annual=252):
    if field not in ('open','close','high','low','volume'):raise ValueError('field')
    rows=[r for r in rows if (not start or r['date']>=start) and (not end or r['date']<=end)]
    if last is not None:
        if not 1<=last<=len(rows):raise ValueError('insufficient history')
        rows=rows[-last:]
    if not rows:raise ValueError('empty sample')
    values=[D(str(r[field])) for r in rows]
    days=[r['date'] for r in rows]
    result=dict(field=field,op=op,count=len(days),start=days[0],end=days[-1])
    def point(i):return dict(date=days[i],value=float(values[i]))
    if op=='summary':
        result.update(total=float(sum(values)),mean=float(sum(values)/len(values)),first=point(0),last=point(-1),
                      maximum=point(values.index(max(values))),minimum=point(values.index(min(values))),
                      up=sum(a<b for a,b in zip(values,values[1:])),down=sum(a>b for a,b in zip(values,values[1:])))
    elif op=='ma':
        if not 1<=window<=len(values):raise ValueError('insufficient history')
        total=sum(values[:window])
        curve={}
        for i in range(window-1,len(values)):
            if i>=window:total+=values[i]-values[i-window]
            curve[days[i]]=float(total/window)
        result.update(window=window,curve=curve,total=float(total),value=curve[days[-1]])
    elif op=='drawdown':
        if min(values)<=0:raise ValueError('nonpositive price')
        peak=a=b=0
        worst=D(0)
        for i,v in enumerate(values):
            if v>values[peak]:peak=i
            change=(v/values[peak]-1)*100
            if change<worst:worst,a,b=change,peak,i
        result.update(percent=float(worst),peak=point(a),trough=point(b))
    elif op in ('return','volatility'):
        if min(values)<=0 or len(values)<2:raise ValueError('invalid return series')
        if op=='return':result.update(percent=float((values[-1]/values[0]-1)*100))
        else:
            if len(values)<3 or not 1<=annual<=366:raise ValueError('volatility sample')
            result.update(annual=annual,method='sample simple returns',percent=100*math.sqrt(annual)*float(stdev(b/a-1 for a,b in zip(values,values[1:]))))
    else:raise ValueError('unknown operation')
    return result

def load(path):
    path=Path(path)
    if path.stat().st_size>10_000_000:raise ValueError('oversize page')
    return path.read_text(encoding='utf-8-sig',errors='replace')

def tool(path,call):
    try:
        if call.get('op')=='repo_days':
            return dict(days=repo_days(call['weekday'],call.get('tenor',1)),assumption='普通工作周，无额外休市',source=SOURCE)
        series=extract(load(path))
        listing={k:[len(v),v[0]['date'],v[-1]['date']] for k,v in series.items()}
        if call.get('op')=='list' or len(series)!=1 and not call.get('series'):
            return dict(series=listing,note='选择具体序列；无可用数据不代表验证通过')
        key=call.get('series') or next(iter(series))
        args={k:call[k] for k in ('op','field','last','window','annual','start','end') if k in call}
        if 'window' in args:args.setdefault('op','ma')
        if args.get('op')=='ma' and 'last' in args and args['last']<args.get('window',20):
            return dict(error='last 限制输入行数，不能小于均线窗口。要看最后几天的均线，请去掉 last 并使用 tail。')
        res=calculate(series[key],**args)
        if 'curve' in res:
            tail=max(1,min(40,int(call.get('tail',40))))
            res['curve']=dict(list(res['curve'].items())[-tail:])
        return dict(series=key,calculation=res,scope='页面内部一致性，不能证明外部行情真实')
    except (TypeError,ValueError,KeyError,ArithmeticError,IndexError) as exc:
        return dict(error=str(exc)[:120])

def repo_days(weekday,tenor=1):
    """Ordinary week only, Mon=0. First settlement T+1, final due settlement T'+1."""
    def next_session(d):
        d+=1
        while d%7>=5:d+=1
        return d
    if not 0<=weekday<5 or not 1<=tenor<=182:raise ValueError('invalid repo term')
    due=weekday+tenor
    while due%7>=5:due+=1
    return next_session(due)-next_session(weekday)

def differs(got,expected):
    shown=D(str(got))
    return abs(shown-D(str(expected)))>D('.5')*D(10)**shown.as_tuple().exponent+D('1e-10')

def audit(source,query,visible=None):
    """Only auto-adjudicate a claim with a known window and comparable basis."""
    if visible is None:
        parser=Text()
        parser.feed(source)
        visible='\n'.join(parser.words)
    # Preserve boundaries between adjacent numeric fields after layout whitespace removal.
    visible=visible.replace('−','-').replace('％','%')
    text=re.sub(r'\s+','',re.sub(r'(?<=\d)\s+(?=\d)','|',visible))
    series=extract(source)
    report=dict(scope='页面内部复算，不验证外部行情真实性',series={k:[len(v),v[0]['date'],v[-1]['date']] for k,v in series.items()},
                checks=[],findings=[])
    def check(code,level,why,fail,**evidence):
        report['checks'].append(dict(code=code,fail=fail,**evidence))
        if fail and not any(f['code']==code for f in report['findings']):
            report['findings'].append(dict(code=code,level=level,why=why))
    if '逆回购' in query+text and 'GC001' in text.upper():
        pattern=r'周([一二三四五])(?:买入?|做|操作|成交)(?:1|一)天期(?:[（(]?GC001[）)]?)?[^。；！？]{0,42}?(?:计息(\d+)天|按(\d+)天计息|[=＝](\d+)天息)'
        for m in re.finditer(pattern,text,re.I):
            if re.search(r'假期|节前|休市|举反例|错误|误区|不是|并非|不应|假设|调休|国庆|春节|\d月\d+日',text[max(0,m.start()-18):m.end()]):continue
            day=repo_days('一二三四五'.index(m[1]))
            got=int(m[2] or m[3] or m[4])
            check('repo_days','S0',f'普通周{m[1]}成交的一天期 GC001，首期与到期交收相隔 {day} 天，页面称 {got} 天。',got!=day,
                  source=SOURCE,basis='无额外休市，首期交收至到期交收',claim=m[0],expected=day)
    daily={k:v for k,v in series.items() if k.lower() not in ('weekly','week','w','monthly','month','m')
           and sum((date.fromisoformat(y['date'])-date.fromisoformat(x['date'])).days<=4 for x,y in zip(v,v[1:]))>=len(v)//2}
    if len(daily)!=1:
        report['skip']='未找到唯一可核验的日线'
        return report
    key,rows=next(iter(daily.items()))
    report.update(selected=key,inputs=rows)
    n=len(rows)
    # Dated MA curves can be inline or stored as parallel date/value arrays.
    for name,data in arrays(source):
        if not re.fullmatch(r'ma[1-9]\d{0,2}',name,re.I):continue
        if not all(isinstance(a,dict) and isinstance(a.get('date'),str) and re.fullmatch(NUMBER,str(a.get('v'))) for a in data):continue
        byday={a['date']:a['v'] for a in data}
        if len(byday)!=len(data) or set(byday)!=set(r['date'] for r in rows):continue
        for row in rows:row.setdefault(name.lower(),byday[row['date']])
    if not re.search(r'(?<![A-Z])(?:EMA|WMA)(?![A-Z])|指数移动平均|指数平滑|加权移动平均|后复权.*前复权|前复权.*后复权',text,re.I):
        periods={int(k[2:]) for r in rows for k in r if k.startswith('ma')}
        periods.update(int(x) for x in re.findall(r'(?<![A-Za-z])MA([1-9]\d{0,2})(?!\d)',text,re.I))
        for period in sorted(periods)[:20]:
            if period>n:continue
            code='ma'+str(period)
            calc=calculate(rows,'ma',window=period)
            required=bool(re.search(rf'(?<![A-Za-z0-9])(?:MA{period}(?!\d)|{period}日(?:移动)?均线)',query,re.I))
            samples=[(r['date'],r[code],calc['curve'][r['date']]) for r in rows if code in r and r['date'] in calc['curve']]
            # Accept only explicit last-day cards, never treat arbitrary hover text as the close.
            if required:
                card=rf'(?:末日|最后一天|最新|{period}日均线)(?:的)?(?:MA{period}|{period}日均线)[：:=为|]?([0-9]+\.\d+)'
                for m in re.finditer(card,text,re.I):
                    samples.append((rows[-1]['date'],m[1],calc['value']))
            if not samples:continue
            bad=[s for s in samples if differs(s[1],s[2])]
            last=next((s for s in bad if s[0]==rows[-1]['date']),None)
            a=last or (bad or samples)[0]
            check(code,'S0' if required and last else 'S1',
                  f'{a[0]} MA{period} 显示 {a[1]}，含当日连续 {period} 个收盘均值 {a[2]:.6g}，共 {len(set(x[0] for x in bad))} 日不符。',bool(bad),
                  calculated=calc,compared=samples,mismatches=bad,terminal=bool(last))
    # Never compare a half-year statistic against a twenty-day chart.
    for m in re.finditer(r'(?:近|最近|过去|全)?(\d{1,4})(?:个交易日|日)(?:窗口|内|区间|收盘价|按收盘价|的){0,4}最大(?:下跌段|回撤)(?:幅度)?[：:]?([^。；%]{0,36}?)([+-]?\d+(?:\.\d+)?)%',text):
        size=int(m[1])
        if not 2<=size<=n or re.search('盘中|最高价|最低价|高低价',m[0]):continue
        ref=calculate(rows,'drawdown',last=size)
        got=m[3].lstrip('+-')
        check('drawdown','S0',f"近{size}日收盘最大回撤为 {ref['percent']:.4f}%（{ref['peak']['date']} 至 {ref['trough']['date']}），页面显示 {m[3]}%。",
              differs(got,abs(ref['percent'])),calculated=ref,claim=m[0])
    for m in re.finditer(r'(?:最近|近|过去)(\d{1,4})(?:个交易日|日)(?:区间)?(最高价|最低价|首尾收盘涨跌幅|收盘涨跌幅|平均成交量|日均成交量)(?:为|是|[：:=])([+-]?\d+(?:\.\d+)?)([%万亿股手元]?)',text):
        size,label,value,unit=m.groups()
        if not 2<=int(size)<=n:continue
        field,metric={'最高价':('high','maximum'),'最低价':('low','minimum'),
                      '平均成交量':('volume','mean'),'日均成交量':('volume','mean')}.get(label,('close','percent'))
        if field=='volume' and (unit or not all('volume' in r for r in rows[-int(size):])):continue
        if (metric=='percent')!=(unit=='%'):continue
        result=calculate(rows,'return' if metric=='percent' else 'summary',field,last=int(size))
        got=result[metric]
        expected=got['value'] if isinstance(got,dict) else got
        code={'close':'return','volume':'mean_volume'}.get(field,field)
        check(code,'S1',f'近{size}日{label}显示 {value}，复算为 {expected:.6g}。',differs(value,expected),
              calculated=result,claim=m[0])
    if all('volume' in r for r in rows) and '成交量' in query:
        peak=calculate(rows,'summary','volume')['maximum']
        for m in re.finditer(r'([0-9][0-9,]*)股[≈=约]([0-9]+(?:\.\d+)?)万手',text):
            units=int(m[1].replace(',',''))
            if peak['value']!=units or peak['date'] not in text:continue
            expected=D(units)/1000000
            check('shares','S1',f'{units} 股按每手 100 股折合 {expected} 万手，显示 {m[2]} 万手。',
                  differs(m[2],expected),claim=m[0],peak=peak,expected=str(expected),shown=m[2])
    if 'volume' in rows[-1] and 'volume' in rows[-2]:
        day=rows[-1]['date']
        tag=rf'(?:{day}|{day[5:]}|{int(day[5:7])}月{int(day[8:])}日)'
        claims=set(re.findall(tag+r'(?:当日|为|呈现)?(放量|缩量)',text))
        # Resolve "today" only where the same report explicitly dates it.
        if claims and re.search(r'(?:今日|当日|今天)[（(]?' + tag,text):
            claims.update(re.findall(r'(?:今日|当日|今天)(?:为|呈现)?(放量|缩量)',text))
        v1,v2=[number(r['volume']) for r in rows[-2:]]
        if len(claims)==2 and v1>0 and v2>0 and not re.search(r'较(?:前|近)?\d+日均量|较均量|相比均量',text):
            check('volume_direction','S1',f'{day} 同时称放量与缩量，成交量由 {v1:g} 变为 {v2:g}，环比 {100*(v2/v1-1):+.2f}%。',
                  True,claims=sorted(claims),calculated=calculate(rows,'return','volume',last=2))
    return report
