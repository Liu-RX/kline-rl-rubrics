"""Rank existing frames by visible changes and edge activity. Scores are selection-only."""
from pathlib import Path
from PIL import Image,ImageChops,ImageStat,ImageFilter
from kline.scoring.atomic import save



def feature(path):
    with Image.open(path) as im:
        s=im.convert('RGB').resize((180,112))
    r,g,b=s.split()
    color=ImageChops.difference(ImageChops.lighter(r,g),ImageChops.darker(r,g))
    a=ImageStat.Stat(color.crop((0,12,90,103))).mean[0]
    b=ImageStat.Stat(color.crop((90,12,180,103))).mean[0]
    return s,abs(a-b),a+b


def plate(src,dest,edge):
    # Keep the original image on top. Magnify two boundary regions underneath.
    with Image.open(src) as im:
        im=im.convert('RGB')
        im.thumbnail((1440,960))
        w,h=im.size
        out=Image.new('RGB',(w,h+h//2),'#eee')
        out.paste(im,(0,0))
        q=max(1,min(w,h)//4)
        for i,left in enumerate((0,w-q)):
            col=im.crop((left,0,left+q,h)).convert('L').filter(ImageFilter.FIND_EDGES)
            starts=range(0,h-q+1,max(1,q//4))
            y=max(starts,key=lambda t:ImageStat.Stat(col.crop((2,t+2,q-2,t+q-2))).mean[0])
            if edge=='top':y=0
            if edge=='bottom':y=h-q
            if edge=='volume':y=int((h-q)*.82)
            tile=im.crop((left,y,left+q,y+q)).resize((h//2,h//2))
            out.paste(tile,(i*w//2,h))
        out.save(dest,quality=94)


def select(d,root,k,folder):
    root=Path(root)
    home=root.parent/'visual'
    if not any((home/name/k).exists() for name in ('browser','probes','supplement')):home=root.parent
    geometry=home/'browser'/k/'geometry'/k
    src=root/'B'/k
    selected={}
    folder.mkdir(exist_ok=True,parents=True)
    def add(name,path,edge='',action=None):
        if not path.is_file():return
        with Image.open(path) as im:
            if min(im.size)<40:return
        plate(path,folder/(name+'.jpg'),edge)
        selected[name]=dict(source=path.name,action=action or name)
    add('base',src/'base.jpg')
    add('zoom',src/'zoom.jpg','top')
    for side in ('15','85'):
        paths=sorted(geometry.glob('zoom_'+side+'_*.jpg'))
        if paths:
            options=[(feature(p),p) for p in paths]
            sample=options[0][0][0]
            def risk(pair):
                (image,asymmetry,ink),p=pair
                difference=ImageStat.Stat(ImageChops.difference(sample,image)).mean
                return asymmetry+sum(difference)/3-ink*.1
            chosen=max(options,key=risk)[1]
            add('edge'+side,chosen,'bottom')
            if chosen!=paths[-1]:
                add('limit'+side,paths[-1],'top')
    add('hover',src/'hover2-full.jpg','volume')
    add('panned',src/'pan1.jpg','bottom')
    # Keep a switched state as well as a default chart even when menus dominate.
    clicked=[]
    for shot in d.get('shots',[]):
        action=shot.get('action',{})
        if action.get('tool')!='click':continue
        for loc in ('probes','supplement'):
            path=home/loc/k/('E'+str(shot['id'])+'.png')
            if path.exists():
                clicked.append((path,action))
                break
    if clicked:
        for i,(path,action) in enumerate(sorted(clicked,key=lambda pair:-feature(pair[0])[1])[:3]):
            add('clicked'+str(i),path,action=action)
    data=dict(frames=selected)
    if d.get('stateReview',{}).get('goals',{}).get('twoAxisZoom'):
        data['twoAxisZoom']=True
    save(folder/'probe.json',data)
    return data
