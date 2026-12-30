"""Reviewed merge policy. Indices refer to the frozen atomic rulebook."""
from kline.legacy.screen_local import BASE, read, save

# Merge only fields read in the same interaction or table.
FIELDS = {
    "02": [(7,12),(17,22)], "04": [(9,14),(28,33)], "05": [(10,14),(27,31)],
    "07": [(7,11),(22,27)], "08": [(11,16),(29,34)], "09": [(7,12),(25,30)],
    "K01": [(25,33)], "K02": [(27,35)], "K03": [(21,26)], "K04": [],
    "K08": [(35,43)], "K09": [(27,35)], "K10": [(27,32)]
}
EXTRA = {
    "02": ["涨跌幅可用逐日收盘序列按披露口径复算","最大回撤可由按时间顺序的收盘峰谷复算"],
    "04": ["两种报价往返切换后恢复原始视图","同日价差按相同字段和明确的方向计算"],
    "05": ["改变框选范围时统计结果随新区间重算"],
    "07": ["跳空排名的计算口径与三个标记使用的口径一致"],
    "08": ["可对照各月反弹表现与整段表现"],
    "09": ["周线由同一交易周日线首开、最高、最低、末收及成交量加总聚合"],
    "K01": ["各类形态计数合计与分类范围内样本量相符","明细涨跌着色按昨收独立判定","逐日表大数按题面使用千分位"],
    "K02": ["滑块缩放后主副图保持同步"],
    "K03": ["成交额与成交量的单位换算可由交付数据核对"],
    "K04": ["每日涨跌幅标签的颜色与该日涨跌幅正负相符","成交量副图明确标出量纲"],
    "K08": ["四象限天数之和等于观察窗有效交易日数"],
    "K09": ["单日涨跌幅着色独立于阴阳线配色","成交量以股为单位"],
    "K10": ["原始、隔离与最终数据可按日期及记录数核对清洗去向"]
}
STYLE = {
    "K01":"上下分层的主副图与摘要布局是否清晰",
    "K02":"量化终端的指标卡与明细表在视觉层级上是否协调",
    "K08":"研报式排版是否使用柔和配色与轻量边框",
    "K09":"双图模块化卡片的视觉层次是否清晰"
}


def build(path):
    draft = read(path)
    key = path.stem.split("_")[-1]
    source = draft["atomic"]
    current = read(BASE.parent/"atomic/rules"/path.name)["objective"]
    if current != source:
        raise ValueError("Review field groups after atomic rules changed: "+path.name)
    fields = {}
    for start,end in FIELDS[key]:
        members = source[start-1:end]
        hover = any(word in members[0] for word in ("悬停","浮窗","悬浮"))
        if not all(any(w in text for w in ("悬停","浮窗","悬浮","明细","附带")) for text in members):
            raise ValueError(members)
        prefix = "悬停同一根蜡烛时浮窗显示" if hover else "留存逐日明细包含"
        names = "开盘价、最高价、最低价、收盘价、成交量"
        if len(members)==6:
            names = "日期、"+names
        if len(members)==9:
            names = "开盘价、最高价、最低价、收盘价、昨收、涨跌幅、"+("成交量" if key=="K09" else "手数")+"、MA5、MA20"
        fields[start] = (prefix+names,list(range(start,end+1)))
    groups = []
    for i,text in enumerate(source,1):
        if i in fields:
            groups.append(fields[i])
        elif not any(start<i<=end for start,end in FIELDS[key]):
            groups.append((text,[i]))
    extra = ["观察窗逐日序列内部连续，无重复、明显缺口或混入的窗外记录"]
    if key in ("02","04","05","07","08","09","K10"):
        extra.append("主图与留存明细同日同口径的行情数值一致")
    if key in ("05","K01","K02","K03","K04","K08","K09"):
        extra.append("成交量柱与主图蜡烛按同一交易日横向对齐")
    if key in ("K01","K08","K09"):
        extra.append("均线首日使用足量窗外历史预热")
    extra.extend(EXTRA[key])
    visual = draft["subjective"][:3] + ["常规视口下蜡烛实体和影线自身能否清楚区分（不重复扣标注遮挡）"]
    if key!="K04":
        visual.append(draft["subjective"][3])
    if key in STYLE:
        visual.append(STYLE[key])
    rules = dict(objective=[g[0] for g in groups]+extra,subjective=visual)
    return dict(rules=rules, members=[g[1] for g in groups],extra=extra,
                old=draft["old"],atomic=source)


if __name__=="__main__":
    for path in (BASE/"rules").glob("*.json"):
        save(BASE/"final"/path.name,build(path))
