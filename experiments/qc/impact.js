// Observe rendered marks only. Coordinates returned in viewport CSS pixels.
(() => {
 const ink = new WeakMap(), ctx=CanvasRenderingContext2D.prototype;
 for(const key of ['height','width']){
   const p=HTMLCanvasElement.prototype, d=Object.getOwnPropertyDescriptor(p,key);
   Object.defineProperty(p,key,{...d,set(v){ink.delete(this);d.set.call(this,v)}});
 }
 for(const key of ['clearRect','fillRect','strokeRect','rect','fillText']){
   const orig=ctx[key];
   ctx[key]=function(...args){
     const result=orig.apply(this,args), c=this.canvas,m=this.getTransform();
     let a=ink.get(c)||[], [x,y,w,h]=args;
     const point=(x,y)=>new DOMPoint(x,y).matrixTransform(m);
     if(key==='fillText'){
       const p=point(y,w);
       a.push([p.x,p.y,0,0,String(x)]);
     }else{
       const l=point(x,y),r=point(x+w,y+h);
       if(Math.abs(r.x-l.x)>=c.width*.96 && Math.abs(r.y-l.y)>=c.height*.96)a=[];
       else if(key!=='clearRect')a.push([Math.min(l.x,r.x),Math.min(l.y,r.y),Math.abs(r.x-l.x),Math.abs(r.y-l.y),'']);
     }
     if(a.length>32000)a=a.slice(-16000);
     ink.set(c,a);return result;
   }
 }
 const box=e=>e.getBoundingClientRect();
 window.chartRead=c=>{
   if(!c.isConnected){
     c=[...document.querySelectorAll('canvas,svg')].filter(el=>el.getBoundingClientRect().right>0&&el.getBoundingClientRect().left<innerWidth&&el.getBoundingClientRect().bottom+scrollY>0).sort((a,b)=>b.clientWidth*b.clientHeight-a.clientWidth*a.clientHeight)[0];
   }
   const {x,y,width:w,height:h}=box(c), sx=w/c.width,sy=h/c.height;
   const marks=c.tagName==='CANVAS'?(ink.get(c)||[]).map(([l,t,u,v,s])=>[l*sx,t*sy,u*sx,v*sy,s]):
      [...c.querySelectorAll('rect,text')].map(e=>{const b=box(e);return [b.x-x,b.y-y,b.width,b.height,e.textContent]});
   const groups={},ticks=[];
   for(const [l,t,u,v,s] of marks){
     if(s && /^\d+[.,]\d+$/.test(s.trim())&&(l<w*.12||l>w*.88))ticks.push([l,t]);
     if(s||u<1||u>w*.16||v<.5||t+v<h*.56||l+u/2<0||l+u/2>w)continue;
     (groups[Math.round(t+v)]??=new Map()).set(Math.round(l+u/2),v);
   }
   const bars=[...(Object.values(groups).sort((a,b)=>b.size-a.size)[0]||[])].sort((a,b)=>a[0]-b[0]);
   const bottom=Number(Object.keys(groups).find(k=>groups[k].size===bars.length));
   // A price-only chart may have no shared volume baseline. Look for regularly
   // spaced, same-width candle bodies instead, without treating them as volume.
   const bodies=new Map();
   for(const [l,t,u,v,s] of marks){
     if(s||u<1||u>w*.12||v<.5||v>h*.85||l<0||l+u>w||t<0||t+v>h)continue;
     const width=Math.round(u*2),cx=Math.round(l+u/2);
     if(!bodies.has(width))bodies.set(width,new Map());
     bodies.get(width).set(cx,t+v/2);
   }
   const series=[...bodies.values()].map(m=>[...m.entries()].sort((a,b)=>a[0]-b[0])).filter(a=>{
     if(a.length<6||a.at(-1)[0]-a[0][0]<w*.45)return false;
     const step=(a.at(-1)[0]-a[0][0])/(a.length-1);
     return a.filter(([l],i)=>Math.abs(l-a[0][0]-i*step)<1.6).length>=a.length*.9;
   }).sort((a,b)=>b.length-a.length)[0]||[];
   const boxes=[],buttons=[];
   for(const e of document.querySelectorAll('body *')){
     if(e===c||e.contains(c)||c.contains(e)||!(e instanceof HTMLElement))continue;
     const b=box(e);
     if(!b.width||!b.height||b.bottom<y||b.top>y+h||b.right<x||b.left>x+w)continue;
     const st=getComputedStyle(e);
     if(st.visibility!=='visible'||+st.opacity<.45)continue;
     if(st.cursor==='pointer'&&b.width<90&&b.height<60&&b.width>=6&&b.height>=6)
       buttons.push([b.x+b.width/2,b.y+b.height/2]);
     if(!['fixed','absolute','sticky'].includes(st.position)||b.width<60||b.height<32||b.width*b.height>w*h*.95)continue;
     const text=e.innerText.trim();
     if(!text||st.backgroundColor==='rgba(0, 0, 0, 0)'&&st.backgroundImage==='none')continue;
     const L=b.left-x,R=b.right-x,T=b.top-y,B=b.bottom-y;
     const covered=(l,t)=>l>=L&&l<=R&&t>=T&&t<=B;
     const area=Math.max(0,Math.min(w,R)-Math.max(0,L))*Math.max(0,Math.min(h,B)-Math.max(0,T))/(w*h);
     const lost=bars.filter(([l,v])=>l>=L&&l<=R&&Math.min(B,bottom)-Math.max(T,bottom-v)>=v*.5).length;
     const candles=bars.length<5?series.filter(([l,t])=>covered(l,t)).length:bars.filter(([cx])=>marks.some(([l,t,u,v,s])=>!s&&u>=1&&u<w*.15&&Math.abs(l+u/2-cx)<2&&t+v<h*.72&&covered(cx,t+v/2))).length;
     boxes.push({text:text.slice(0,240),area:+area.toFixed(3),lost,candles,axis:ticks.filter(p=>covered(...p)).length});
   }
   const bodyCount=new Set([...bodies.values()].flatMap(g=>[...g.keys()])).size;
   return {x,y,w,h,bars,series,bodyCount,boxes,buttons,ticks:ticks.length,dates:marks.map(a=>a[4]).filter(s=>/\d[年.\/-]\d/.test(s)&&!/^\d+\.\d+$/.test(s)),text:document.body.innerText};
 };
})();
