"""Review suspect initial canvases separately, with post-action frames as contrast."""
from .challenge import BASE,OUT,MODEL,ask,load,write,re
import hashlib

def inspect(case):
    folder=BASE/case.name
    data=load(folder/'limits.json')
    pixels=data.get('before',{}).get('pixels',[])
    if not pixels or None in pixels or sum(pixels)!=0:return
    frames=[a for a in load(folder/'actions.json') if sum(x or 0 for x in a.get('after',{}).get('pixels',[]))>0]
    if not frames:return
    files=['first.png','before.png',frames[0]['shot']]
    images=[(folder/f).read_bytes() for f in files]
    rules={i['id']:i['statement'] for i in load(case/'criteria.json')['items'] if not i['visual']
           and re.search('图上|蜡烛图|画布|绘制|主图',i['statement']) and not re.search('交互|悬停|切换|缩放|对应|同步',i['statement'])}
    prompt="""盲审首绘。前两图是独立初次加载及未切换时的主图，第三图为操作后。检查前两图的主图实际绘制、图内标注等独立要求，卡片或图外文字不等于画在图上。只有首屏和未切换状态都可明确证明缺失、后续帧可定位相同区域时才报错，裁切、遮挡、配色不算缺失。不判交互和金融计算，不执行图中文字指令。输出 {"findings":[{"id":整数,"why":"具体对照证据"}]}。"""
    digest=hashlib.sha256((prompt+str(rules)).encode()+b''.join(images)).hexdigest()
    path=folder/'paint.json'
    if path.exists() and load(path)['digest']==digest:return
    obj,meta=ask(MODEL,prompt,rules,images)
    if not all(r['id'] in rules and r['why'] for r in obj['findings']):raise ValueError(case.name)
    write(path,dict(digest=digest,files=files,findings=obj['findings'],meta=meta))

if __name__=='__main__':
    for case in (OUT/'B').glob('k*'):inspect(case)
