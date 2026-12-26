"""Counter-screen archived pages for misleading chart semantics outside the first interaction tests."""
from .real50_grade import *
def counter(k):
    src=OUT/'instrumented'/k
    imgs=[(n,(src/(n+'.jpg')).read_bytes()) for n in 'initial priceL priceR volR wheel2 narrow'.split() if (src/(n+'.jpg')).exists()]
    call(k,'diverse/semantics','''这次专门寻找会使用户误读行情或无法完成操作的其他缺陷，排除浮窗遮挡、拖选、平移、整图空白。任务依次检查 1. 逐日读数与图中日期、蜡烛方向和量柱是否对应、十字线指向是否正确，2. 主副图单位量级、轴、时间范围、图例及卡片是否自相矛盾，3. 用户明示要的读数能否获得，4. 窄屏760px时图或操作区是否实质不可用。逐张读图，不能凭截图没看到就判缺失；不判最终文字答复、行情真实性或题面之外的功能。忽略常规轻微叠字。只报有具体证据且严重的缺陷，列可复查的截图名、两个矛盾事实与直接影响，不足则空。返回 JSON {"issues":[{"issue":"具体单个问题","level":"S1","why":"依据"}]}''',dict(query=pages[k]['query']),imgs)
if __name__=='__main__':
    api.home=OUT/'diverse/log'
    with ThreadPoolExecutor(50) as ex:list(ex.map(counter,pages))
