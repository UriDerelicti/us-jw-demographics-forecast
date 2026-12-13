import sys,pickle,json; sys.path.insert(0,'/home/claude')
import numpy as np, jwmodel as J
from scipy.stats import spearmanr
st=pickle.load(open('runstate.pkl','rb')); acc=st['acc']; print("accepted",len(acc))
T=30; yrs={'2025':10,'2031':16,'2036':21,'2045':30}
def run(P,sw=None):
    Q=dict(P); o=J.simulate(Q,T=T,sw=sw,full=True); return o
res=[]; 
for P in acc:
    o=run(P)
    E=o['E'];Z=o['Z']
    res.append(dict(hyp=P['hyp'],E=E/E[0],EZ=(E+Z)/(E[0]+Z[0]),M=o['M']/o['M'][0],Prep=o['Prep']/o['Prep'][0],C=o['C']/o['C'][0],B=o['B'],pim=o['pim'],Zs=Z/(E+Z),
        Eabs=E,Mabs=o['M'],Prabs=o['Prep'],fl=o['flows']))
def q(a,p): return np.percentile(a,p)
print("\n== E/E2015 (strictly engaged) ==")
for hyp in ('ALL','H0','H1'):
    sel=[r for r in res if hyp=='ALL' or r['hyp']==hyp]
    print(hyp,len(sel))
    for y,t in yrs.items():
        v=np.array([r['E'][t] for r in sel]); w=np.array([r['EZ'][t] for r in sel])
        print("  %s  E: med %.2f [10-90: %.2f-%.2f]   E+Z: med %.2f [%.2f-%.2f]"%(y,q(v,50),q(v,10),q(v,90),q(w,50),q(w,10),q(w,90)))
print("\n== observables relative to 2015 (what Watchtower would report) ==")
for y,t in yrs.items():
    m=np.array([r['M'][t] for r in res]); p=np.array([r['Prep'][t] for r in res]); c=np.array([r['C'][t] for r in res])
    print("  %s M: med %.2f [%.2f-%.2f] | P_rep: med %.2f [%.2f-%.2f] | C: med %.2f [%.2f-%.2f]"%(y,q(m,50),q(m,10),q(m,90),q(p,50),q(p,10),q(p,90),q(c,50),q(c,10),q(c,90)))
# claim tests
def claim(r): return r['E'][16]<=0.55 and r['E'][21]<=0.30
for hyp in ('ALL','H0','H1'):
    sel=[r for r in res if hyp=='ALL' or r['hyp']==hyp]
    a=np.mean([r['E'][16]<=0.55 for r in sel]); b=np.mean([r['E'][21]<=0.30 for r in sel]); c_=np.mean([claim(r) for r in sel])
    a2=np.mean([r['EZ'][16]<=0.55 for r in sel]); b2=np.mean([r['EZ'][21]<=0.30 for r in sel])
    print("P(E<=0.55 by 2031)=%.3f  P(E<=0.30 by 2036)=%.3f  both=%.3f | broad(E+Z): %.3f %.3f  [%s n=%d]"%(a,b,c_,a2,b2,hyp,len(sel)))
mn=min(r['E'][21] for r in res); print("min E2036 ratio in ensemble: %.3f ; min E2031: %.3f"%(mn,min(r['E'][16] for r in res)))
# hidden decline implied 2015-2025
v=np.array([r['E'][10] for r in res]); print("\nimplied E2025/E2015: med %.2f [%.2f-%.2f]; H0 med %.2f ; H1 med %.2f"%(q(v,50),q(v,10),q(v,90),np.median([r['E'][10] for r in res if r['hyp']=='H0']),np.median([r['E'][10] for r in res if r['hyp']=='H1'])))
# derived diagnostics
bf=np.array([P['B_fam0']/28358. for P in acc]); gg=np.array([P['gamma_g0'] for P in acc]); dr=np.array([P['d_rho'] for P in acc]); pim0=np.array([P['pim0'] for P in acc]); pim25=np.array([r['pim'][10] for r in res]); zs25=np.array([r['Zs'][10] for r in res]); zs0=np.array([r['Zs'][0] for r in res])
print("family share of 2015 baptisms: med %.2f [%.2f-%.2f]"%(q(bf,50),q(bf,10),q(bf,90)))
print("implied Memorial guests per (E+Z) member 2015: med %.2f [%.2f-%.2f]"%(q(gg,50),q(gg,10),q(gg,90)))
print("implied baptism-propensity drift d_rho/yr: med %.3f [%.3f-%.3f]; H0 med %.3f; H1 med %.3f"%(q(dr,50),q(dr,10),q(dr,90),np.median([P['d_rho'] for P in acc if P['hyp']=='H0']),np.median([P['d_rho'] for P in acc if P['hyp']=='H1'])))
print("PIMO share 2015: med %.2f [%.2f-%.2f]; 2025: med %.2f [%.2f-%.2f]"%(q(pim0,50),q(pim0,10),q(pim0,90),q(pim25,50),q(pim25,10),q(pim25,90)))
print("Zoom/nominal share of (E+Z): 2015 med %.2f ; 2025 med %.2f [%.2f-%.2f]"%(q(zs0,50),q(zs25,50),q(zs25,10),q(zs25,90)))
# exit composition 2015-2025 and 2025-2036
def comp(r,a,b):
    f=r['fl'][a:b]; tot=sum(x['D']+x['casc']+x['idio']+x['fade']+x['clos'] for x in f)+1e-9
    return [sum(x[k] for x in f)/tot for k in ('D','casc','idio','fade','clos')]
c1=np.median([comp(r,0,10) for r in res],axis=0); c2=np.median([comp(r,10,21) for r in res],axis=0)
print("share of losses from E (deaths,cascade,idio,fade,closure) 2015-25:",np.round(c1,2)," 2025-36:",np.round(c2,2))
# ablations
abl={'all on (baseline)':{}, 'no cascade after 2025':{'casc':False},'no closures after 2025':{'clos':False},'no AI->conversion':{'aiconv':False},
 'no AI->youth':{'aiy':False},'no AI->entrant thresholds':{'aithr':False},'no AI->youth idio exits':{'aiint':False},'no education-policy effect':{'edu':False},
 'no AI effects at all':{'aiconv':False,'aiy':False,'aithr':False,'aiint':False},
 'no cascade & no closures':{'casc':False,'clos':False},
 'demography only (no cascade, closures, AI, edu)':{'casc':False,'clos':False,'aiconv':False,'aiy':False,'aithr':False,'aiint':False,'edu':False}}
print("\n== post-2025 ablations: median E ratio vs 2015 (10-90) ==")
out_abl={}
for name,sw in abl.items():
    v31=[];v36=[]
    for P in acc:
        o=run(P,sw); v31.append(o['E'][16]/o['E'][0]); v36.append(o['E'][21]/o['E'][0])
    out_abl[name]=(np.percentile(v31,[10,50,90]),np.percentile(v36,[10,50,90]))
    print("  %-48s 2031: %.2f (%.2f-%.2f)  2036: %.2f (%.2f-%.2f)"%(name,out_abl[name][0][1],out_abl[name][0][0],out_abl[name][0][2],out_abl[name][1][1],out_abl[name][1][0],out_abl[name][1][2]))
# sensitivity
names=[k for k in J.PRIORS if k not in ('rho1_extra',)]+['wf','wc','wn','E_min','H_idio','H_pol','rho_c']
y=np.log(np.array([r['E'][21] for r in res])); rows=[]
for k in names:
    x=np.array([P[k] for P in acc],float)
    if np.std(x)<1e-12: continue
    rho,p=spearmanr(x,y); rows.append((k,rho,p))
rows.sort(key=lambda t:-abs(t[1]))
print("\n== Spearman rank corr with log(E2036/E2015), top 15 ==")
for k,rho,p in rows[:15]: print("  %-10s %+.2f  (p=%.3g)"%(k,rho,p))
pickle.dump(dict(res=res,out_abl=out_abl,rows=rows),open('analysis.pkl','wb'))
