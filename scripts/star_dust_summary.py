# Summary table for docs/STAR_DUST.md from a val.jsonl written by scripts/star_dust_check.py (samples A and B):
# median ours/published with a bootstrap 95% range, within 10%, within 3 sigma beside the median error bar.
import json, numpy as np, sys
R=[json.loads(l) for l in open(sys.argv[1])]
R=list({r['tic']:r for r in R}.values())
ok=[r for r in R if r.get('old') and r.get('new')]
print('stars',len(R),'measured',len(ok))
rng=np.random.default_rng(1)
def boot(x):
    b=[np.median(rng.choice(x,len(x))) for _ in range(4000)]; return np.percentile(b,[2.5,97.5])
def stats(sub,lab):
    if not sub: return
    o=np.array([r['old'][0]/r['R_pub'] for r in sub]); n=np.array([r['new'][0]/r['R_pub'] for r in sub])
    zo=np.array([abs(r['old'][0]-r['R_pub'])/np.hypot(r['old'][1],r['R_pub_e']) for r in sub]); zn=np.array([abs(r['new'][0]-r['R_pub'])/np.hypot(r['new'][1],r['R_pub_e']) for r in sub])
    eo=np.median([r['old'][1]/r['old'][0] for r in sub]); en=np.median([r['new'][1]/r['new'][0] for r in sub])
    bo,bn=boot(o),boot(n)
    print(f"{lab}: n={len(sub)} median old {np.median(o):.3f} ({bo[0]:.2f}-{bo[1]:.2f}) new {np.median(n):.3f} ({bn[0]:.2f}-{bn[1]:.2f}) | within10% old {np.sum(abs(o-1)<0.1)} new {np.sum(abs(n-1)<0.1)} | 3sig old {np.sum(zo<3)} new {np.sum(zn<3)} | median rel err bar old {eo:.3f} new {en:.3f} | over+10% new {np.sum(n>1.1)} under-10% new {np.sum(n<0.9)}")
stats(ok,'all')
for lo,hi in ((0,0.05),(0.05,0.15),(0.15,0.2),(0.2,0.3),(0.3,9),(0.2,9)):
    stats([r for r in ok if lo<=(r['ebv'] or 0)<hi], f'E(B-V) {lo}-{hi}')
