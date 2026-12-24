"""Conservative V1 overlay: only add independently proven financial failures."""
from datetime import date,timedelta
from decimal import Decimal
import re
from rollout.anchor_audit import factor_at
from v2.workspace import Workspace

def disclosure(text,lookup):
    # Restrict to adjacent calendar dates. Holidays and incomplete series remain unruled.
    pattern = r'(\d{4}-\d\d-\d\d)\s*(?:发生|为)?(?:区间外)?(?:除权除息日?[（(]复权因子(?:跳变|由)|复权因子跳变|因子由)'
    for match in re.finditer(pattern,text):
        if re.search(r'若|假设|并非|并不是|不是|否认|假如|如果|未发生',text[max(0,match.start()-14):match.start()]):continue
        s=match[1]
        try:prev=(date.fromisoformat(s)-timedelta(days=1)).isoformat()
        except ValueError:continue
        a,b=lookup(prev),lookup(s)
        if a and b and Decimal(a)==Decimal(b):
            return f'声明 {s} 因子变化，底稿 {prev} 与 {s} 均为 {b}'


def verify(workspace,symbol,terms):
    owners=[i for i,t in terms.items() if '复权计算说明' in t]
    answer=workspace/'final_answer.md'
    if len(owners)!=1 or answer.is_symlink() or not answer.is_file():return {}
    ws=Workspace(workspace)
    reason=disclosure(answer.read_text(encoding='utf-8-sig'),lambda day:factor_at(ws,symbol,day))
    if not reason:return {}
    i=owners[0]
    return {i:dict(id=i,score=0,why=reason,source='factor')}
