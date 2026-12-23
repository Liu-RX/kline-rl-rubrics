"""One independent Rollcraft judge per delivery and arm; no previous scores."""
from pathlib import Path
import argparse,fcntl,json,subprocess,time
from concurrent.futures import ThreadPoolExecutor
from .prepare import prepare,write,ROOT
from .remote import run

DATA=ROOT.parent/'pangu_stage2_kline_delivery_20261208'
OUT=ROOT/'evaluation/v2/five'
QUESTIONS=['kline_04','kline_05','kline_09','kline_extra_K02','kline_extra_K03']
IMAGE='sha256:84c210e8aca8e379086cb8d5178c3d1b7ae0dbadd552e7480c77e40678cbf137'
MODEL='qwen4-max'
HOST='ali-codex'
BASE='lrx/finance/five'
def load(p):return json.loads(p.read_text())

def freeze(arm):
    for q in QUESTIONS:
        rules=load(OUT/'expert'/f'{q}.json' if arm=='E' else ROOT/'evaluation/p0/spec'/f'{q}.json')
        query=(DATA/'queries'/f'{q}.txt').read_text().strip()
        for n in range(1,6):
            k=f'{q}__r{n:02d}'
            case=OUT/arm/k
            prepare(DATA/'tasks'/k/'workspace',query,rules,case,MODEL,IMAGE)
            if arm=='E':
                criteria=load(case/'criteria.json')
                assert len(criteria['items'])==len(rules['refs'])
                for item,ref in zip(criteria['items'],rules['refs']):
                    item['dimension']=ref.lstrip('+')[0]
                write(case/'criteria.json',criteria)
            spec=load(case/'spec.json')
            spec['name']='judge-'+arm.lower()+'-'+k
            lines=spec['prompt'].splitlines()
            if arm in 'BC':
                lines[2]='根据题意自主测试交互、检查操作后画面、实际下载内容和计算结果，记录实际尝试的入口、动作及前后状态。'
            lines[0]+=' 建议首轮并行读取 criteria.json、final_answer.md 和文件清单，脚本合并测试，read 并行看图，避免大段打印源码和行情。'
            lines[-1]+=' 每项理由限40汉字。用 write 直接写完整 JSON，禁止空判，写好即结束。'
            if arm!='B':
                from .financial import calculate
                write(case/'recomputed.json',calculate(case,query))
                spec['inputs'].append('recomputed.json')
                lines.insert(-1,'已提供标准金融工具复算结果 /app/recomputed.json，请读取并和交付逐项核对，区分原始值与复权值。无底稿时自行补算。')
            spec['prompt']='\n'.join(lines)
            write(case/'spec.json',spec)
            if arm!='B':assert load(case/'hashes.json')==load(OUT/'B'/k/'hashes.json')
            else:
                a=load(ROOT/'evaluation/agent/standalone'/f'{k}.json')
                assert a['terms']==rules['objective']+rules['subjective']
    print('frozen',arm,flush=True)


def batch(arm,workers,keys,*,retry=False):
    jobs=sorted((OUT/arm).glob('*/spec.json'),key=lambda p:(p.parent.name[-2:],p.parent.name))
    def one(path):
        k=path.parent.name
        if keys and k not in keys:return
        with (path.parent/'batch.lock').open('a') as lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                print('busy',arm,k,flush=True)
                return
            launch(path,k)
    def launch(path,k):
        if (path.parent/'done').exists() and not retry:return
        print('start',arm,k,time.ctime(),flush=True)
        try:
            run(HOST,'five/'+arm+'/'+k,MODEL,True,retry=retry)
            (path.parent/'done').touch()
            print('finished',arm,k,time.ctime(),flush=True)
        except Exception as e:print('failed',arm,k,type(e).__name__,flush=True)
    with ThreadPoolExecutor(workers) as pool:list(pool.map(one,jobs))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('arm',choices=list('BCDE'))
    ap.add_argument('--freeze',action='store_true')
    ap.add_argument('--workers',type=int,default=8)
    ap.add_argument('--only',nargs='+')
    args=ap.parse_args()
    if args.freeze:freeze(args.arm)
    else:batch(args.arm,args.workers,args.only)
