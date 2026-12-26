"""Separate assessment of material obstruction using raw browser screenshots only."""
from .real50_grade import *
def audit(k):
    src=OUT/'instrumented'/k
    imgs=[(n,(src/(n+'.jpg')).read_bytes()) for n in 'initial priceL priceR volL volR'.split() if (src/(n+'.jpg')).exists()]
    call(k,'overlay_review','''你只审大浮窗在图内反复挡住重要行情，按用户标准给出独立判断。参考例：60根中遮13根量柱、12根中遮3根量柱，或者遮住大块连续蜡烛，属于S1。依次为初始、主图左右悬停、下图左右悬停。对比底图判断被盖住的真实蜡烛或量柱和大概占比，多处反复明显遮住约五分之一或更多才判S1。局部挡个别柱体、浮窗在空白区或仅碰标签不算。必须指出遮住对象、所处区间及截图名，只给一个最终判断，输出 JSON {"issues":[{"issue":"浮窗","level":"S1或S2或S3","why":"依据"}]}''',{},imgs)
if __name__=='__main__':
    api.home=OUT/'overlay_review'
    with ThreadPoolExecutor(50) as ex:list(ex.map(audit,pages))
