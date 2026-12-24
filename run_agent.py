"""Primary entry point. Default uses the 65 debug products and frozen inputs."""
import argparse,subprocess,sys
from agent_harness import ROOT,HOME,read,save
from agent_run import tasks,rules_for

def standalone(held,finance=False):
    """Output a no-teacher candidate score and keep the three independent logs."""
    for q in tasks(held):
        for r in q['runs']:
            t=r['run_id']
            folder=HOME/'runs'/t
            d=read(folder/'decision.json')
            challenge=read(folder/'self.json')
            n=len(rules_for(q)['objective'])
            rows=[[*x[:2],'decision',x[2]] for x in d['rows']]
            for i,(why,ident) in challenge['findings'].items():
                rows[int(i)-1]=[0,why,'self',ident]
            if (folder/'conflicts.json').exists():
                for i,(v,why) in read(folder/'conflicts.json')['rows'].items():
                    if not v:rows[int(i)-1]=[v,why,'conflicts',int(i)]
            if (folder/'export.json').exists():
                e=read(folder/'export.json')
                if e['parent']!=challenge['digest']:raise ValueError('stale export')
                rows[e['index']-1]=[0,e['row'][1],'export',e['row'][2]]
            if (folder/'focus.json').exists():
                f=read(folder/'focus.json')
                if f['score']<=rows[n][0]:rows[n]=[f['score'],f['reason'],'focus',f['image']]
            if finance and not held:
                from agent_harness import OUT,DATA
                from v1_finance import verify
                symbol=read(OUT/'market'/(t+'.json'))['symbol']
                for i,event in verify(DATA/'tasks'/t/'workspace',symbol,dict(enumerate(d['terms'][:n],1))).items():
                    if rows[i-1][0]:rows[i-1]=[0,event['why'],'factor',i]
            save(HOME/('standalone_finance' if finance else 'standalone')/(t+'.json'),dict(rows=rows,terms=d['terms'],score=sum(x[0] for x in rows)/len(rows)))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--held',action='store_true',help='also judge 25 held products')
    parser.add_argument('--standalone',action='store_true',help='no historical verdicts or blind feedback')
    parser.add_argument('--refresh',action='store_true',help='rebuild frozen debug evidence before judging')
    parser.add_argument('--factor-check',action='store_true',help='also check factor change claims on the P0 workspace')
    args=parser.parse_args()
    if args.factor_check and (args.held or not args.standalone):
        parser.error('--factor-check requires --standalone without --held')
    def stage(name,*flags):
        subprocess.run([sys.executable,'-X','utf8',name+'.py',*flags],cwd=ROOT,check=True)
    if args.refresh:
        for tool in ['p0_market','p0_browser','p0_check','p0_indicators']:stage(tool)
    for held in ([False,True] if args.held else [False]):
        flags=['--held'] if held else []
        root=HOME.parent/'loop' if held else HOME
        if args.refresh or any(not (root/'probes'/(r['run_id']+'.json')).exists() for q in tasks(held) for r in q['runs']):
            stage('loop_probe',*([] if held else ['--dev']))
        for tool in ['agent_run','agent_selfcheck','agent_focus']:stage(tool,*flags)
        if not held:
            stage('agent_export')
            stage('agent_conflicts')
        standalone(held,args.factor_check)
        if not args.standalone:
            stage('agent_review',*flags)
            if not held:stage('agent_resolve')
    if not args.standalone:stage('agent_publish',*(['--held'] if args.held else []))

if __name__=='__main__':main()
