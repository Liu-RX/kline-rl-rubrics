"""Regenerate from the task using the QC library as coverage anchors."""
from kline.legacy.regress_judge import atomic,Services,ask,ROOT,OUT,BASE,held,read,save,ThreadPoolExecutor
import time,hashlib,json
LOOP=ROOT/'evaluation/loop'
VIS=['常驻标注及其底色是否遮住蜡烛实体或影线，检查默认与缩放视图。',
     '图上标注之间是否相互遮挡或被绘图区边界裁切，影响数值或日期辨读。',
     '日期轴、价格轴和量轴是否清晰可读，检查与滑块、图例和其它面板的重叠。',
     '默认页面统计与说明的布局是否可读，检查内容溢出、重叠、对比度和题面明确的视觉要求。']
GEN="""只依据原始query与通用质检锚点重新编写可执行布尔规则。返回 {"objective":["..."],"extra":[]}。objective与输入anchors严格一一对应，顺序与数量不能变，每条简洁单一。数字日期口径按题面，未指定布局或交付位置不得加限制。悬停和逐日明细各自合并同类字段，附件可用。切换后实际同步，悬停须初次成功。图文解释无矛盾、无未定义占位属于通用质量。分析意图不能仅看标题，明确怎样才算回答了问题。extra仅可补入题面明确要求、目前尚未覆盖的独立规则，最多两条，无则空。禁止来源、取数时间、链接核查。排除美观与遮挡，另有专评。"""

def generate(q):
    anchors=read(OUT/'rules'/(q['id']+'.json'))['objective']
    payload=dict(query=q['query'],anchors=anchors,count=len(anchors))
    dest=LOOP/'rules'/(q['id']+'.json')
    digest=hashlib.sha256((GEN+json.dumps([payload,VIS])).encode()).hexdigest()
    if dest.exists() and read(dest).get('digest')==digest:return
    for attempt in range(6):
        try:
            res=ask(GEN,payload)
            obj=res['objective']
            if len(obj)!=len(anchors):raise ValueError(len(obj))
            terms=obj+res.get('extra',[])[:2]
            assert all(isinstance(x,str) and x.strip() for x in terms)
            save(dest,dict(objective=terms,subjective=VIS,digest=digest))
            return
        except (KeyError,TypeError,ValueError,AssertionError):
            payload['retry']='严格生成'+str(len(anchors))+'条主规则，先逐项编号核对'
    raise RuntimeError(q['id'])

if __name__=='__main__':
    atomic.client=Services.load(ROOT.parent/'1214_model_api_config')
    with ThreadPoolExecutor(5) as pool:list(pool.map(generate,held()))
