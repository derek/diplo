# Sample C (docs/star_dust/sample_c_RULE.md): pick 30 dusty NASA planets and 30 NASA false positives from the TOI list.
import sys, numpy as np, pandas as pd
sys.path.insert(0,'/mnt/project-files/shared-data')
import lccache as lc
t = lc.toi_table(max_age_days=30)
t = t[t['TFOPWG Disposition'].isin(['CP','KP','FP'])]
t = t[(t['Stellar Distance (pc)'] > 150) & t['Stellar Eff Temp (K)'].between(4500, 7500) & t['Period (days)'].between(0.5, 20)]
t = t.drop_duplicates('TIC ID')
tic = lc.tic_info([int(x) for x in t['TIC ID']])
eb = dict(zip(tic['_tic'].astype(int), tic['ebv']))
t['ebv'] = [eb.get(int(x)) for x in t['TIC ID']]
t = t[pd.to_numeric(t['ebv'], errors='coerce') >= 0.15]
out = []
for grp, sel in (('planet', ['CP','KP']), ('fp', ['FP'])):
    g = t[t['TFOPWG Disposition'].isin(sel)]
    print(grp, len(g))
    out.append(g.sample(n=min(30, len(g)), random_state=1206).assign(group=grp))
pd.concat(out)[['group','TIC ID','TOI','TFOPWG Disposition','Period (days)','Epoch (BJD)','Duration (hours)','Depth (ppm)','Stellar Distance (pc)','ebv']].to_csv('/tmp/val3/sample.csv', index=False)
