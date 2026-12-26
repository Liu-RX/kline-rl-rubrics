"""Audit reference only, independent of evaluated proposals and probe outputs."""
from .real50_grade import *
def audit(k):
    src=OUT/'instrumented'/k
    for _ in range(600):
        if (src/'dates.json').exists():break
        time.sleep(1)
    else:return
    imgs=[(n,(src/(n+'.jpg')).read_bytes()) for n in 'initial priceL volR zoom drag panRest wheel2 wheel3 wheel6'.split() if (src/(n+'.jpg')).exists()]
    call(k,'audit','''独立核实历史人工意见。截图依次原始、主图和量区悬停、缩放、拖动和释放、多次放大和缩小。逐条原子化并判级，证据不足写S3并注未验证。确认高危必须说明可复看的截图名和关键读数受损。特别避免仅部分蜡烛在边缘截断就升为严重、把主图与量图分区误认成缺失、将固定数据栏等效读数误做无悬浮。另独立搜寻人工未写的S0/S1，包括严重浮窗、越界、卡死、错位等。禁止用其他问题代替原反馈。返回 JSON {"issues":[{"source":"人工或新增","issue":"具体单个问题","level":"S1","why":"截图名+事实与损害"}]}。''',dict(query=pages[k]['query'],notes=gold[k]['notes']),imgs)
if __name__=='__main__':
    gold=read(OUT/'gold.json')
    with ThreadPoolExecutor(50) as ex:list(ex.map(audit,pages))
