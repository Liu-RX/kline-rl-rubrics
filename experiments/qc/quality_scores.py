"""Legacy report columns in points, independent of the selected formal Reward."""
from kline.scoring.reward_schemes import causes, calculate


def scores(d):
    values,counts,_,_ = calculate(d)
    return dict(counts,cap=round(100*values['A'],5),raw=round(100*values['C'],5),
                fixed=round(100*values['B']),hybrid=round(100*values['D'],5))
