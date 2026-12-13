import numpy as np, jwmodel as J
from scipy.optimize import brentq
OB=J.OBS
TM=OB['M25']/OB['M15']; TC=OB['C25']/OB['C15']; TB=OB['B25']/OB['B15']; TPM=OB['PM25']

def ev(P,key,x,which):
    P[key]=float(np.exp(x)); o=J.simulate(P,T=11,full=False)
    return (o['M'][10]/o['M'][0] if which=='M' else o['C'][10]/o['C'][0])

def evB(P,x):
    P['d_rho']=float(x); o=J.simulate(P,T=11,full=False); return o['B'][10]/o['B'][0]

def solveB(P):
    f=lambda x: evB(P,x)-TB
    lo,hi=-0.07,0.07
    flo,fhi=f(lo),f(hi)
    if flo>0 or fhi<0: return None
    return float(brentq(f,lo,hi,xtol=2e-4))

def solve(P,key,which,target,guess=None):
    f=lambda x: ev(P,key,x,which)-target
    lo,hi=np.log(1e-4),np.log(0.25)
    if guess is not None:
        a,b=np.log(guess)-0.5,np.log(guess)+0.5
        fa,fb=f(a),f(b)
        if fa>0 and fb<0: lo,hi=a,b
    flo=f(lo) if guess is None or lo==np.log(1e-4) else None
    if flo is None or lo==np.log(1e-4):
        flo=f(np.log(1e-4)); fhi=f(np.log(0.25))
        if flo<0: return None,'too_much_decline_even_at_min'
        if fhi>0: return None,'cannot_reach_decline'
        lo,hi=np.log(1e-4),np.log(0.25)
    x=brentq(f,lo,hi,xtol=2e-3)
    return float(np.exp(x)),'ok'

def calibrate(P):
    st=J.build_static(P); S=J.init_state(P,st)
    if P['infeas']: return False,P['infeas']
    if P['gamma_g0']<0: return False,'guests_negative'
    P['H_idio']=0.005; P['H_pol']=0.03; P['d_rho']=0.0
    hp,msg=solve(P,'H_pol','C',TC)
    if hp is None: return False,'C:'+msg
    P['H_pol']=hp
    h,msg=solve(P,'H_idio','M',TM)
    if h is None: return False,'M:'+msg
    P['H_idio']=h
    for rnd in range(3):
        hp,msg=solve(P,'H_pol','C',TC,guess=P['H_pol'])
        if hp is None: return False,'C2:'+msg
        P['H_pol']=hp
        d=solveB(P)
        if d is None: return False,'B_unsolvable'
        P['d_rho']=d
        h,msg=solve(P,'H_idio','M',TM,guess=P['H_idio'])
        if h is None: return False,'M2:'+msg
        P['H_idio']=h
    o=J.simulate(P,T=11,full=False)
    Mr=o['M'][10]/o['M'][0]; Cr=o['C'][10]/o['C'][0]; Br=o['B'][10]/o['B'][0]
    P['chk']=dict(Mr=Mr,Cr=Cr,Br=Br)
    if abs(Mr-TM)>0.006 or abs(Cr-TC)>0.012: return False,'nonconv'
    if abs(Br/TB-1)>0.01: return False,'nonconvB'
    if abs(P['d_rho'])>0.035: return False,'d_rho_outside_prior'
    # analytic publisher-reporting solve so that P_rep/M(2025)=verified 0.5286
    need=(TPM*o['M'][10]-o['E'][10])/o['Z'][10]
    if not (0.0<=need<=1.0): return False,'PM25_infeasible'
    if P['hyp']=='H0':
        P['rho0']=need; P['rho1']=need
    else:
        if need<P['rho0']: return False,'PM25_infeasible'
        P['rho1']=need
    return True,'accepted'
