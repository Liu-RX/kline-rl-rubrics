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
    path=folder/'retry.json'
    write(path,spec)
    subprocess.run(['rsync','-az',str(path),f'{HOST}:{BASE}/{a}/{k}/spec.json'],check=True)
    try:batch(a,1,[k],retry=True)
    finally:subprocess.run(['rsync','-az',str(original),f'{HOST}:{BASE}/{a}/{k}/spec.json'],check=True)

if __name__=='__main__':retry(*sys.argv[1:])
