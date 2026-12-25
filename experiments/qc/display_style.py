"""Veto screenshot-only hollow claims when repeated chart bodies have directional tint."""
from .display_density import OUT, HOME, read, save, Path, sync_playwright

INIT="""(() => {
  const p=CanvasRenderingContext2D.prototype, last=new WeakMap();
  window.bodyPairs=[];
  for (const op of ['fillRect','strokeRect']) {
    const orig=p[op];
    p[op]=function(x,y,w,h){
      if(op==='fillRect') last.set(this,[x,y,w,h,this.fillStyle]);
      else {
        const a=last.get(this);
        if(a && w>=3 && h>=3 && [x,y,w,h].every((v,i)=>Math.abs(v-a[i])<=1))
          window.bodyPairs.push([a[4],this.strokeStyle]);
      }
      return orig.apply(this,arguments)
    }
  }
})()"""
STYLES="""() => {
 const pairs=window.bodyPairs;
 for(const el of document.querySelectorAll('[_echarts_instance_]')){
   const chart=window.echarts?.getInstanceByDom(el);
   if(!chart)continue;
   chart.getModel().eachSeriesByType('candlestick',s=>{
     const d=s.getData();
     for(let i=0;i<d.count();i++){
       const st=d.getItemVisual(i,'style');
       if(st)pairs.push([st.fill,st.stroke]);
     }
   });
 }
 return pairs.filter(p=>p.every(c=>typeof c==='string'));
}"""

def probe():
    paths=read(HOME/'inputs.json')
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for file in OUT.glob('*/review.json'):
            if not read(file)['groups']:continue
            source=Path(paths[file.parent.name]).resolve()
            page=browser.new_page(offline=True,service_workers='block',viewport={'width':1440,'height':900})
            page.route('**/*',lambda r:r.continue_() if r.request.url==source.as_uri() else r.abort())
            page.add_init_script(INIT)
            page.goto(source.as_uri(),timeout=12000)
            page.wait_for_timeout(900)
            save(file.parent/'styles.json',page.evaluate(STYLES))
            page.close()
        browser.close()
if __name__=='__main__':
    probe()

def hue(css):
    """Conservative recognition of red or green, allowing a semi-transparent tint."""
    import re
    if re.fullmatch('#[0-9a-fA-F]{6}',css):
        r,g,b=[int(css[i:i+2],16) for i in (1,3,5)]
    elif re.fullmatch(r'rgba?\([\d., ]+\)',css):
        vals=[float(x) for x in css[css.index('(')+1:-1].split(',')]
        if len(vals) not in (3,4) or len(vals)==4 and vals[3]<0.1:return None
        r,g,b=vals[:3]
    else:return None
    if r-max(g,b)>=20:return '红'
    if g-max(r,b)>=20:return '绿'
    return None

def counterevidence(styles,why):
    """Only challenge explicit same-side claims. Unknown styles leave results intact."""
    import re
    for side in ('红','绿'):
        if not re.search(side+r'[^，。；]{0,35}空心',why):continue
        fills=[c for c,s in styles if hue(s)==side]
        if len(fills)>=3 and all(hue(c)==side for c in fills):
            return f'{side}色轮廓对应 {len(fills)} 次同色系填充，含 {fills[0]}。撤回空心扣分。'
    return ''
