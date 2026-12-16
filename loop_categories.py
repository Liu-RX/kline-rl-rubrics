"""Primary review dimension by 1-based rule ID for the nine published specs."""
from loop_rules import OUT,read

# Data, calculation, interaction, chart, delivery, interpretation.
GROUPS = ['行情数据', '指标计算', '交互', '图表呈现', '交付与明细', '分析解释']
RULE_IDS = {
    '01': ('1-6 19', '14-15', '8-10', '11-13 21', '7 17-18', '16 20'),
    '10': ('2-6 23', '15-18', '9-10', '7-8 11-14 25', '1 21-22', '19-20 24 26'),
    'K05': ('2-4 21', '5-9 11-12', '10 16-19', '13-15 20 23', '1', '22'),
    'K06': ('2-4 19-20', '5-7', '12-13 15', '8-11 14 16 22', '1 17-18', '21'),
    'K07': ('1-2 4 22-23', '5-9', '17-20', '10-16 25', '3 21', '24'),
    '05': ('3-5 21-22 25-26', '10-13 16 18', '6 8-9 24', '2 7 14-15 17 23', '1 19-20', ''),
    'K04': ('2 19-21 25', '3-9 18', '', '10 14-17 22-24', '1', '11-13'),
    '09': ('2-3 10 18-19 21-22', '12 14 20', '5-6 8-9 15-16', '4 7 11 13', '1 17', ''),
    'K02': ('3-5 7 33 36 38', '8-9 24-28 32', '18-21 35 37', '6 10-17 22-23 34', '1-2 29-31', '')
}


def annotate(q):
    rules=q['rules']
    by_id={}
    for group, ranges in zip(GROUPS, RULE_IDS[q['id'].split('_')[-1]], strict=True):
        for block in ranges.split():
            ends=block.split('-')
            for i in range(int(ends[0]),int(ends[-1])+1):
                if i in by_id:
                    raise ValueError((q['id'],i))
                by_id[i]=group
    n=len(rules['objective'])
    if set(by_id)!=set(range(1,n+1)):
        raise ValueError(f"Update categories for {q['id']}")
    q['categories']=[by_id[i+1] for i in range(n)]+['视觉']*len(rules['subjective'])
    if not q.get('debugNote'):
        q['anchors']=read(OUT/'rules'/(q['id']+'.json'))['objective']
    for r in q['runs']:
        if len(r['rows'])!=len(q['categories']):
            raise ValueError(r['run_id'])
