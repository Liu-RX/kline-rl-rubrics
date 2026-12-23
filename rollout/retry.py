"""Retry a rejected report, explicitly restating schema and protecting screenshot originals."""
import subprocess,sys
from .experiment import OUT,HOST,BASE,batch,load,write

REMINDER="""
注意 visual 字段是唯一评分类型依据，与 dimension 无关。visual=false 的条目即使属 V 维也只许 0 或 1，必要条件部分缺失判 0；只有 visual=true 才可 0.5。若原生工具会写同名截图，请先将页面及其依赖复制到 /app/preview 目录，在副本上运行原生工具，其他测试仍可使用原件，绝不要覆盖原件。"""

def retry(a,k):
    assert a in 'BCDER' and k.isidentifier()
    audits=list((OUT/'verified'/a/k).glob('*/audit.json'))
    assert audits and all('invalid' in load(p) for p in audits)
    folder=OUT/a/k
    original=folder/'spec.json'
    spec=load(original)
    spec['prompt']+=REMINDER
    if len(audits)>=2 and all(load(p)['state']=='failed' for p in audits):
        spec['prompt']='硬性预算提醒。请合并所有交互到一个 Playwright 脚本，禁止打印整页源码或大量逐日数据。第 8 轮前完成取证，最迟第 10 轮直接 write 全部判分 JSON，先交卷再结束。\n'+spec['prompt']
    path=folder/'retry.json'
    write(path,spec)
    subprocess.run(['rsync','-az',str(path),f'{HOST}:{BASE}/{a}/{k}/retry.json'],check=True)
    batch(a,1,[k],retry=True)

if __name__=='__main__':retry(*sys.argv[1:])
