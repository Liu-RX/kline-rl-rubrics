"""Live investigation and fresh-context adversarial reinspection."""
import shutil,sys
from concurrent.futures import ThreadPoolExecutor
from .trial import BASE,DATA,load,save,digest
from .batch import seed
from .judge import Tools,investigate
from .ledger import ledger

EXTRA="""
预采的专项操作为独立会话，点击、悬停、拖动按时间顺序，补查会话仍在默认态。先读预采记录。检查聚合周或框选必须引用实际动作，框选用选中日期区间调用math复算；周线须验证周悬停而不只看日线。用已核对的同标的行情。检查已披露因子变化日与实际差异，不强求披露。未测不能给0。留意数字、单位、功能遗漏和异常通过，不要求题外功能。"""
CHALLENGE="""
你是独立反例复核员。provisional是另一位评审的暂定判断，理由可能错误，不要沿用其证据编号。主动提出工具调用寻找可以推翻通过项的反例，重新核对异常值、复权日期、手股换算、周聚合、选区和操作后状态，检查误扣，尤其检查已通过的项目。证据充分才修改，重新独立提交所有所列判据。"""

def append(t,tool,result):
    t.log.append(dict(id=len(t.log)+1,call=dict(tool=tool),result=result))


def prepare(t,c,spec):
    key=c['id']
    seed(t,c,'')
    folder=BASE/'states'/key
    for entry in load(folder/'log.json'):
        action=entry['call']['tool']
        if action in ('center_chart','view'):continue
        e=dict(entry,id=len(t.log)+1,session='专项操作')
        result=e.get('result',{})
        if 'image' in result:
            dest='state'+result['image']
            shutil.copyfile(folder/result['image'],t.folder/dest)
            result.update(image=dest)
            result.pop('before',None)
        t.log.append(e)
    from .panel_checks import check_panel
    crosscheck=check_panel(c)
    if crosscheck:
        append(t,'math',dict(origin='交付CSV与独立专项操作对照',**crosscheck))
    info=ledger(t,key,spec['market'])
    save(t.folder/'ledger.json',info)
    if 'source' in info:
        append(t,'math',info)
        for i,(meta,data) in t.sources.items():
            if meta['path'] in info['source']['files'] and meta['count']>=info['source']['count']:
                t.call(dict(tool='math',series=i,start=spec['market']['start'],end=spec['market']['end'],
                            basis='factor_end' if spec['market']['anchor'] else 'as_saved',volume_unit='shares'))
    return info


def run(c,review=False):
    key=c['id']
    folder=BASE/('challenge' if review else 'initial')/key
    home=DATA/'tasks'/key/'workspace'
    spec=load(BASE/'release'/(c['query_id']+'.json'))
    version=spec.pop('version')
    assert digest(spec)==version
    challenge=None
    if review:
        old=load(BASE/'initial'/key/'decision.json')
        assert old['version']==version
        challenge={i['id']:[i['score'],i['why']] for i in old['rows']}
    if (folder/'decision.json').exists():
        assert load(folder/'decision.json')['version']==version
        return
    folder.mkdir(exist_ok=True,parents=True)
    t=Tools(home/c['pages'][0],None,folder,home)
    try:
        prepare(t,c,spec)
        items=[i for i in spec['items'] if not i.get('metric')]
        if challenge:challenge={n:challenge[i['id']] for n,i in enumerate(items,1)}
        result=investigate(dict(spec,items=items),t,'qwen4-max',1 if review else 2,
                           home/'final_answer.md',instruction=EXTRA+(CHALLENGE if review else ''),challenge=challenge)
        save(folder/'decision.json',dict(version=version,**result))
        print(key,review,round(result['coverage'],2),flush=True)
    finally:
        t.close()


if __name__=='__main__':
    def task(c):
        try:
            run(c,'review' in sys.argv)
        except Exception as e:
            print(c['id'],type(e).__name__,str(e)[:100],flush=True)
            return False
        return True
    with ThreadPoolExecutor(4) as p:
        raise SystemExit(int(not all(list(p.map(task,load(BASE/'cases.json'))))))
