// Optional path trace. Coordinates in CSS viewport pixels at snapshot time.
(() => {
 const P=CanvasRenderingContext2D.prototype, traces=new WeakMap(), paths=new WeakMap()
 function hook(name,fn){
   const real=P[name]
   P[name]=function(...args){fn(this,...args);return real.apply(this,args)}
 }
 const point=(c,x,y)=>{const p=c.getTransform().transformPoint({x,y});return [p.x,p.y]}
 function record(c,kind,pts,label=''){
   if(!pts?.length || c.globalAlpha<.35)return
   const a=traces.get(c.canvas)||[]
   if(a.length<12000)a.push([kind,pts,label])
   traces.set(c.canvas,a)
 }
 hook('clearRect',(c,x,y,w,h)=>{if(x<=0&&y<=0&&w>=c.canvas.width/c.getTransform().a*.95&&h>=c.canvas.height/c.getTransform().d*.95)traces.delete(c.canvas)})
 hook('beginPath',c=>paths.set(c,[]))
 for(const op of ['moveTo','lineTo','bezierCurveTo','quadraticCurveTo'])
   hook(op,(c,...a)=>{
     let p=paths.get(c);if(!p||p.length>6000)return
     p.push(point(c,...a.slice(-2)))
   })
 hook('rect',(c,x,y,w,h)=>paths.set(c,[point(c,x,y),point(c,x+w,y+h)]))
 for(const op of ['fill','stroke'])hook(op,c=>record(c,op,paths.get(c)?.slice()))
 hook('fillRect',(c,x,y,w,h)=>record(c,'rect',[point(c,x,y),point(c,x+w,y+h)]))
 if(window.__qcDetails){
   hook('strokeRect',(c,x,y,w,h)=>record(c,'outline',[point(c,x,y),point(c,x+w,y+h)],c.lineWidth*c.getTransform().a))
   hook('arc',(c,x,y,r,a,b)=>{
     if(Math.abs(a-b)>=6.27)record(c,'circle',[point(c,x-r,y-r),point(c,x+r,y+r)])
   })
 }
 hook('fillText',(c,s,x,y)=>{
    const m=c.measureText(s)
    record(c,'text',[point(c,x-m.actualBoundingBoxLeft,y-m.actualBoundingBoxAscent),point(c,x+m.actualBoundingBoxRight,y+m.actualBoundingBoxDescent)],String(s).slice(0,100))
 })
 window.__qcGeometry=()=>Array.from(document.querySelectorAll('canvas')).flatMap(el=>{
   const b=el.getBoundingClientRect()
   if(b.width<200||b.height<80||!el.checkVisibility())return []
   return [[...traces.get(el)||[]].map(([k,pts,t])=>[k,pts.map(([x,y])=>[Math.round(b.x+x*b.width/el.width),Math.round(b.y+y*b.height/el.height)]),t])]
 })
})()
