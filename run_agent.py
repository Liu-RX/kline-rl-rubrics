"""Primary entry point. Default uses the 65 debug products and frozen inputs."""
import argparse,subprocess,sys,os
from agent_harness import ROOT,HOME,read,save
from agent_run import tasks,rules_for

def standalone(held,finance=False,restore=False,eight=True):
    """Output a no-teacher candidate score and keep the three independent logs."""
    restore=restore or eight
    if restore:
        from agent_run import atomic
        cfg=dict(line.split('=',1) for raw in (ROOT.parent/'model_config').read_text(encoding='utf-8-sig').splitlines()
                 if (line:=raw.strip()).startswith(('model_url=','model_key=')))
        atomic.client=atomic.Services(cfg['model_url'].rstrip('/'),cfg['model_key'],'','')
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
            if not held and (folder/'conflicts.json').exists():
                conflicts=read(folder/'conflicts.json')
                valid=all(int(i)<=n and d['terms'][int(i)-1]==a['term'] for i,a in conflicts['required'].items())
                for i,(v,why) in (conflicts['rows'] if valid else {}).items():
                    if not v:rows[int(i)-1]=[v,why,'conflicts',int(i)]
            if not held and (folder/'export.json').exists():
                e=read(folder/'export.json')
                if e['parent']==challenge['digest']:
                    rows[e['index']-1]=[0,e['row'][1],'export',e['row'][2]]
            if not restore and (folder/'focus.json').exists():
                f=read(folder/'focus.json')
                if f['score']<=rows[n][0]:rows[n]=[f['score'],f['reason'],'focus',f['image']]
            if finance and not held:
                from agent_harness import OUT,DATA
                from v1_finance import verify
                symbol=read(OUT/'market'/(t+'.json'))['symbol']
                for i,event in verify(DATA/'tasks'/t/'workspace',symbol,dict(enumerate(d['terms'][:n],1))).items():
                    if rows[i-1][0]:rows[i-1]=[0,event['why'],'factor',i]
            if restore:
                from experiments.qc.restored import live
                from agent_harness import DATA
                from agent_run import ask
                mode='standalone_finance_visual' if finance else 'standalone_visual'
                if eight:
                    mode='standalone_finance_eight' if finance else 'standalone_eight'
                out=HOME/mode
                visual=rules_for(q)['subjective']
                if eight or visual:
                    page=DATA/'tasks'/t/'workspace'/r['pages'][0]
                    result=live(ask,out,t,q['query'],visual or ['主图绘制及可读性'],
                                rows[:n],folder,page,complete_views=eight)
                    if eight:
                        from human_qc import probes
                        from experiments.qc.mandatory import finish
                        reward=q.get('reward',{})
                        checks=reward['human_review'] if 'human_review' in reward else probes(q['query'])
                        result=finish(ask,out,t,q['query'],checks,d['terms'][:n],result)
                        from formal_reward import finalize
                        result=finalize(result,page,q['query'],out/'impact'/t,ask,
                                        atoms=reward['atoms'],visual_rows=rows[n:],
                                        shot_folder=out/'supplement'/t,agent_folder=folder)
                    save(out/(t+'.json'),dict(result,objectiveTerms=d['terms'][:n]))
                else:
                    save(out/(t+'.json'),dict(objective=rows,objectiveTerms=d['terms'],rules={},rows=[],score=sum(x[0] for x in rows)/len(rows)))
                continue
            save(HOME/('standalone_finance' if finance else 'standalone')/(t+'.json'),dict(rows=rows,terms=d['terms'],score=sum(x[0] for x in rows)/len(rows)))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--held',action='store_true',help='also judge 25 held products')
    parser.add_argument('--standalone',action='store_true',help='mandatory eight-category visual QC, no historical verdicts or blind feedback')
    parser.add_argument('--refresh',action='store_true',help='rebuild frozen debug evidence before judging')
    parser.add_argument('--factor-check',action='store_true',help='also check factor change claims on the P0 workspace')
    visual_mode=parser.add_mutually_exclusive_group()
    visual_mode.add_argument('--legacy-visual',action='store_true',help='replay the original standalone judge without mandatory checks')
    visual_mode.add_argument('--restored-visual',action='store_true',help='standalone reward with split checks, per-frame probes and additive review')
    args=parser.parse_args()
    eight=args.standalone and not (args.legacy_visual or args.restored_visual)
    if eight:
        os.environ['KLINE_ATOMIC_RUN']='1'
    if args.legacy_visual and not args.standalone:
        parser.error('--legacy-visual requires --standalone')
    if args.restored_visual and not args.standalone:
        parser.error('--restored-visual requires --standalone')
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
        for tool in ['agent_run','agent_selfcheck']:stage(tool,*flags)
        if not (args.restored_visual or eight):stage('agent_focus',*flags)
        if not held:
            stage('agent_export')
            stage('agent_conflicts')
        standalone(held,args.factor_check,args.restored_visual,eight)
        if not args.standalone:
            stage('agent_review',*flags)
            if not held:stage('agent_resolve')
    if not args.standalone:stage('agent_publish',*(['--held'] if args.held else []))

if __name__=='__main__':main()
