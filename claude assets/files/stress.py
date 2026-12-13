import sys,pickle; sys.path.insert(0,'/home/claude')
import numpy as np, jwmodel as J
st=pickle.load(open('runstate.pkl','rb')); acc=st['acc']
def run(P,over=None,sw=None):
    Q=dict(P); 
    if over: Q.update(over)
    return J.simulate(Q,T=30,sw=sw,full=True)
stress=dict(AI_loss=1.0,t_ai=9.0,w_ai=0.7,d_edu=0.5,t_edu=10.0,d_aiy=0.5,d_thr=0.25,ai_int=1.5,h_proj=0.03)
v31=[];v36=[];v45=[]; base36=[]
for P in acc:
    o=run(P,stress); E=o['E']/o['E'][0]; v31.append(E[16]); v36.append(E[21]); v45.append(E[30])
    base36.append(run(P)['E'][21]/run(P)['E'][0])
pc=lambda a:np.percentile(a,[0,10,50,90,100])
print("STRESS CORNER (all post-2025 AI/edu/closure parameters at prior extremes, onset 2024):")
print(" E2031/E2015 min,10,50,90,max:",np.round(pc(v31),2)); print(" E2036/E2015:",np.round(pc(v36),2)); print(" E2045/E2015:",np.round(pc(v45),2))
print(" draws with E2031<=0.55: %.3f ; E2036<=0.30: %.3f ; both: %.3f"%(np.mean(np.array(v31)<=0.55),np.mean(np.array(v36)<=0.30),np.mean((np.array(v31)<=0.55)&(np.array(v36)<=0.30))))
# required average annual loss
for name,e25 in (('model median E2025',0.79),('claim path if smooth from 2015',0.5**(10/16))):
    r36=0.25/e25; print("  to hit 0.25 by 2036 from %.2f (%s): need %.1f%%/yr over 2025-36 (baseline model median 2025-36: %.1f%%/yr)"%(e25,name,100*(r36**(1/11)-1),100*((0.62/0.79)**(1/11)-1)))
# SY2026-2028 predictions (absolute observables)
print("\nPRE-REGISTERED PREDICTIONS (model-conditional): median [10-90]")
for hyp in ('H0','H1'):
    sel=[P for P in acc if P['hyp']==hyp]
    outs=[run(P) for P in sel]
    for t,y in ((11,2026),(12,2027),(13,2028),(16,2031),(21,2036)):
        M=np.array([o['M'][t] for o in outs]); Pr=np.array([o['Prep'][t]*(1.0) for o in outs]); C=np.array([o['C'][t] for o in outs]); B=np.array([o['B'][t] for o in outs])
        print(" %s SY%d: Memorial %.0fk [%.0f-%.0f] | P_rep %.0fk [%.0f-%.0f] | congregations %.0f [%.0f-%.0f] | baptisms %.1fk [%.1f-%.1f]"%(hyp,y,np.median(M)/1e3,np.percentile(M,10)/1e3,np.percentile(M,90)/1e3,np.median(Pr)/1e3,np.percentile(Pr,10)/1e3,np.percentile(Pr,90)/1e3,np.median(C),np.percentile(C,10),np.percentile(C,90),np.median(B)/1e3,np.percentile(B,10)/1e3,np.percentile(B,90)/1e3))
