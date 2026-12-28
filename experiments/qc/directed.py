"""One bounded round on unresolved drawings or P0 interaction conflicts."""
from PIL import Image
from .range_evidence import save,read
import shutil

def edges(path):
    with Image.open(path) as image:
        im=image.convert('RGB').resize((240,160))
    xs=[x for x in range(240) if sum(abs(r-g)>45 for r,g,b in [im.getpixel((x,y)) for y in range(14,149)])>=4]
    return [min(xs)/240,(239-max(xs))/240] if len(xs)>=8 else None

def collect(d,sources,p0,folder):
    folder.mkdir(parents=True,exist_ok=True)
    hints=[];log={}
    for s in ['B','A']:
        for check in d['visualDelta'][s]['checks']:
            if check['value']!=1 or len(hints)>=2:continue
            h=check['hint']
            if 'label' in h and len(h['label'])>80:continue
            src=sources[s]
            name=h['shot']
            x,y,r,b=h['region']
            with Image.open(src/(name+'.jpg')) as im:
                l,t=(x+r)//2,(y+b)//2
                crop=im.crop((max(0,l-75),max(0,t-54),min(im.width,l+75),min(im.height,t+54)))
                w,hgt=crop.size
                plate=Image.new('RGB',(900,648+562),'#ddd')
                plate.paste(crop.resize((6*w,6*hgt)),((900-6*w)//2,(648-6*hgt)//2))
                plate.paste(im.resize((900,562)),(0,648))
                shot='detail'+str(len(hints))
                plate.save(folder/(shot+'.jpg'),quality=98)
            hint=dict(h,shot=shot,region=[420,300,480,360],original=h['region'],source=name,
                      kind='复测上方六倍局部正中央，下方为全图。'+h['kind'])
            if 'hover' in h:
                shutil.copyfile(src/(h['hover']+'.jpg'),folder/(h['hover']+'.jpg'))
                hint['kind']+='。按浮窗开收价差÷相邻两刻度价差×刻度像素间距，与实测height对比。逐数列出；单看像竖线不代表有实体。'
            if 'volume' in h:hint['kind']+='。对照邻柱和主副图分隔线，区分单根越界与全图叠画。'
            hints.append(hint)
    def panel(names,kind,metrics):
        frames=[]
        for name in names:
            with Image.open(p0/(name+'.jpg')) as im:
                im.thumbnail((960,460));frames.append(im.copy())
        plate=Image.new('RGB',(max(f.width for f in frames),sum(f.height for f in frames)))
        y=0
        for f in frames:plate.paste(f,(0,y));y+=f.height
        plate.save(folder/(names[-1]+'.jpg'),quality=94)
        hints.append(dict(owner='U',kind='从上至下'+kind,shot=names[-1],region=[0,0,plate.width,plate.height],action=names,metrics=metrics))
    if (p0/'observations.json').exists():
        obs=read(p0/'observations.json')
        names=['rest','pan0','pan1']
        if all((p0/(n+'.jpg')).exists() for n in names):
            a,b,c=log['edgeFractions']=[edges(p0/(n+'.jpg')) for n in names]
            if a and b and c and max(b[0]-a[0],c[1]-a[1])>.17 and len(hints)<2:
                panel(names,'放大移出、右拖三次松开、反向三次松开。核实左右空白比例、日期跨度、是否恢复及对读数影响。合理留白不扣。',log['edgeFractions'])
        delta=log['dragDelta']=obs.get('dragDifference',{}).get('change',0)
        if delta>.05 and len(hints)<2 and all((p0/(n+'.jpg')).exists() for n in ['base','drag1','drag28']):
            panel(['base','drag1','drag28'],'初始、相同起止点一次移动和28步移动。按日期核实是否拖选区间异常缩小，普通平移差异不扣。',delta)
    result=dict(hints=hints,observations=log,status='rechecked' if hints else ('no_conflict' if log else 'missing'))
    save(folder/'observations.json',result)
    return result
