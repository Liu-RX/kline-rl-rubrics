from kline.legacy.render_probe import BASE,read,save,queries,held
from kline.legacy.p0_market import OUT
from statistics import median
from math import isfinite


def candles(plot):
    bars={}
    lengths=[abs(a-b) for x,a,b,c in plot.get('lines',[])]
    for x,a,b,color in plot.get('lines',[]):
        if not all(map(isfinite,(x,a,b))):continue
        top,bot=sorted([a,b])
        if bot-top>plot['height']*.45 and lengths.count(bot-top)>1:continue
        options=[]
        for u,y,z,fill,w in plot.get('boxes',[]):
            if not all(map(isfinite,(u,y,z,w))):continue
            if abs(u-x)>1.25 or w<=0:continue
            l,h=sorted([y,z])
            err=max(0,top-l,h-bot)
            if err<=4 or (l<=bot and h>=top and color==fill and err<plot['height']*.15):
                options.append((err+abs(u-x),l,h,w,str(fill)))
        if options:
            _,l,h,w,fill=min(options)
            if x not in bars or bot-top<bars[x][2]-bars[x][1]:
                bars[x]=[x,top,bot,l,h,fill,w]
    xs=sorted(bars)
    if len(xs)<4:return []
    step=median(b-a for a,b in zip(xs,xs[1:]))
    return [bars[x] for x in xs if any(abs(abs(y-x)-step)<max(1.1,step*.08) for y in xs if y!=x)]


def fit(bars,view):
    n=len(view)
    if len(bars)<4:return dict(status='未定位',bars=len(bars))
    step=median(b[0]-a[0] for a,b in zip(bars,bars[1:]))
    slots={round((b[0]-bars[0][0])/step):b for b in bars}
    if len(bars)>=n or len(slots)<len(bars)*.96:slots=dict(enumerate(bars))
    days=sorted(view)
    def test(offset):
        pairs=[(d,slots[i+offset]) for i,d in enumerate(days) if i+offset in slots]
        if len(pairs)<min(n,len(bars))*.8:return None
        pts=sorted((view[d][k],b[j]) for d,b in pairs for k,j in [('h',1),('l',2)])
        size=max(1,len(pts)//4)
        slopes=[(y-z)/(a-b) for (a,y),(b,z) in zip(pts[:size],pts[-size:]) if a!=b]
        if not slopes or median(slopes)>=0:return None
        slope=median(slopes)
        bias=median(y-slope*x for x,y in pts)
        rows=[]
        for d,b in pairs:
            v=view[d]
            expect=[bias+slope*p for p in (v['h'],v['l'],max(v['o'],v['c']),min(v['o'],v['c']))]
            dist=[round(abs(x-y),3) for x,y in zip(expect,b[1:5])]
            rows.append(dict(day=d,x=b[0],observed=b[1:5],expected=expect,error=dist,color=b[5],
                             direction=(v['c']>v['o'])-(v['o']>v['c'])))
        return median(max(r['error']) for r in rows),rows,slope,bias
    trials=[t for i in range(min(0,len(bars)-n),max(0,len(bars)-n)+1) if (t:=test(i))]
    if not trials:return dict(status='未定位',bars=len(bars))
    err,rows,slope,bias=min(trials,key=lambda t:t[0])
    tol=2.1+abs(slope)*.0051
    bad=[r['day'] for r in rows if max(r['error'])>tol]
    missing=sorted(set(days)-{r['day'] for r in rows})
    return dict(status='映射不确定' if err>tol else '待复核' if bad or missing else '吻合',
                bars=len(bars),n=n,checked=len(rows),median=err,tol=tol,slope=slope,bias=bias,
                bad=bad,missing=missing,rows=rows)


def evaluate(t,view,key='initial',index=0):
    obj=read(BASE/'draw'/(t+'.json'))
    plots=obj.get('plots' if key=='initial' else key,[])
    results=[fit(candles(p),view) for p in plots]
    return min(results,key=lambda x:x.get('median',1e8)) if results else dict(status='未定位')


if __name__=='__main__':
    for q in queries():
        for r in q['runs']:
            t=r['run_id']
            m=read(OUT/'market'/(t+'.json'))
            v=m['view']
            if q['id']=='kline_04':v={d:m['rows'][d] for d in v}
            result=evaluate(t,v)
            save(BASE/'dev'/(t+'.json'),result)
            if result['status']!='吻合':print(t,result['status'],result.get('bars'),len(result.get('bad',[])),result.get('median'))
