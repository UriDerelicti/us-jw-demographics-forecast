"""
JW US contraction model (mean-field cohort model + congregation-node module).
Every parameter that has no public measurement is drawn from a *stated prior range* (a modelling choice, NOT data).
Observed US anchors used: SYR endpoints 2015 & 2025 (M, C, B), SYR 2025 P_rep/M, Pew 2014 age/sex, NCHS 2024 life tables.
"""
import numpy as np
from scipy.special import betainc

# ---- NCHS United States Life Tables 2024 (NVSR 75-05, Tables 2-3): qx by single year of age 0..99; age 100+ -> 1
QM = np.array([0.005886,0.000444,0.000289,0.000239,0.000177,0.000161,0.000149,0.000137,0.000122,0.000104,
0.000092,0.000100,0.000146,0.000237,0.000358,0.000488,0.000612,0.000727,0.000831,0.000926,
0.001028,0.001131,0.001217,0.001278,0.001322,0.001360,0.001407,0.001470,0.001556,0.001657,
0.001759,0.001856,0.001949,0.002040,0.002133,0.002229,0.002334,0.002448,0.002574,0.002706,
0.002855,0.003010,0.003152,0.003275,0.003395,0.003529,0.003703,0.003928,0.004209,0.004533,
0.004894,0.005279,0.005680,0.006100,0.006559,0.007039,0.007582,0.008254,0.009068,0.009968,
0.010888,0.011794,0.012706,0.013641,0.014627,0.015689,0.016983,0.018174,0.019493,0.020850,
0.022217,0.023870,0.025771,0.027815,0.030162,0.032905,0.035853,0.038564,0.043719,0.048014,
0.053909,0.059306,0.066965,0.073424,0.082267,0.090583,0.100272,0.112582,0.126066,0.140756,
0.156662,0.173770,0.192044,0.211415,0.231786,0.253029,0.274988,0.297481,0.320310,0.343262,1.0])
QF = np.array([0.005161,0.000356,0.000229,0.000170,0.000155,0.000134,0.000122,0.000113,0.000107,0.000104,
0.000104,0.000111,0.000127,0.000153,0.000186,0.000223,0.000259,0.000293,0.000323,0.000352,
0.000384,0.000418,0.000448,0.000471,0.000491,0.000510,0.000535,0.000574,0.000629,0.000696,
0.000767,0.000834,0.000899,0.000960,0.001021,0.001087,0.001159,0.001238,0.001323,0.001413,
0.001512,0.001617,0.001719,0.001818,0.001922,0.002041,0.002182,0.002341,0.002514,0.002702,
0.002909,0.003139,0.003387,0.003658,0.003962,0.004287,0.004653,0.005094,0.005611,0.006175,
0.006751,0.007328,0.007922,0.008548,0.009222,0.009963,0.010839,0.011666,0.012552,0.013498,
0.014470,0.015649,0.017112,0.018741,0.020826,0.023080,0.025764,0.028037,0.032269,0.035463,
0.040007,0.044761,0.050473,0.056333,0.062861,0.070216,0.079436,0.089684,0.101026,0.113521,
0.127213,0.142133,0.158288,0.175666,0.194222,0.213884,0.234549,0.256081,0.278317,0.301068,1.0])
assert len(QM)==101 and len(QF)==101

# ---- verified observed anchors (US) ----
OBS = dict(M15=2475339., M25=2377763., C15=14063., C25=11803., B15=28358., B25=23848., PM25=1256919./2377763.)
AGES = np.arange(12,101); NA = len(AGES)
KA = 26            # unbaptised children/youth ages 0..25
K = 16             # threshold bins on [0,1]; bin K = "never"
TAU = np.append((np.arange(K)+0.5)/K, np.inf)
NC = 600           # simulated congregation nodes (each stands for C15/NC real ones)

def S_logit(t,t0,w): return 1.0/(1.0+np.exp(-(t-t0)/w))
def S_ai_f(t,t0,w):
    if t<8: return 0.0
    b=S_logit(8,t0,w); return float(np.clip((S_logit(t,t0,w)-b)/(1-b),0,1))

def beta_bins(mu,kap,p_never):
    a,b = mu*kap,(1-mu)*kap
    cdf = betainc(a,b,np.linspace(0,1,K+1)); g=np.diff(cdf)
    g = g/g.sum()*(1-p_never)
    return np.append(g,p_never)

# ---------------- priors: (lo,hi,status) ----------------
PRIORS = {
 'alpha15':(0.40,0.56,'WEAK: verified P_rep/M=0.529 (2025) implies E+Z>=0.53*M, so values far below 0.40 need implausibly large Z'),
 'zeta0':(0.02,0.25,'NO DATA'), 'lam_pre':(0.4,1.6,'NO DATA (Pew 2014 34% born-in retention bounds born-in part only)'),
 'm_Z':(0.5,0.95,'NO DATA'), 'm_K':(0.6,1.0,'NO DATA'), 'm_X':(0.0,0.25,'NO DATA'),
 'rho0':(0.0,0.4,'NO DATA'), 'TFR':(0.9,2.4,'NO DATA (no JW-specific rate found)'), 'm_mort':(0.85,1.25,'NO DATA (general-pop tables x multiplier)'),
 'teen0':(0.01,0.05,'NO DATA'), 'k_kin':(2.5,6.0,'NO DATA'), 'r_out0':(1.5,2.6,'Pew 2014: 34% retention => out/in ~1.9'),
 'a_b':(0.05,0.35,'NO DATA'), 'a_l':(0.04,0.30,'NO DATA'), 'phi_Z':(0.2,0.7,'NO DATA'),
 'f0':(0.003,0.04,'NO DATA'), 'f_inc':(0.0,0.15,'NO DATA'), 'gam_p':(0.0,3.0,'NO DATA'), 'f_q':(0.0,0.15,'NO DATA'),
 'h_ZX':(0.02,0.2,'NO DATA'), 'h_ZE':(0.0,0.03,'NO DATA'),
 'p_never':(0.1,0.8,'NO DATA'), 'mu_tau':(0.2,0.7,'NO DATA'), 'kap_tau':(2.5,12.0,'NO DATA'), 'eta':(0.2,1.0,'NO DATA'),
 'zeta_priv':(0.3,0.9,'NO DATA'), 's_att':(0.3,1.0,'NO DATA'),
 'Delta0':(0.02,0.30,'NO DATA'), 'T_rec':(2.0,10.0,'NO DATA'), 'om_e':(0.0,2.0,'NO DATA'), 'p_e':(0.08,0.30,'NO DATA'),
 'sig_n':(0.4,0.9,'NO DATA (only mean size known)'), 'sig_m':(0.2,0.6,'NO DATA'), 'rho_sa':(0.2,0.8,'NO DATA'),
 'eps_e':(4.0,9.0,'NO DATA (elders per 100 members)'), 'h_e':(0.03,0.12,'NO DATA'), 'b_burn':(0.0,2.0,'NO DATA'),
 'kap_app':(0.6,1.1,'NO DATA'), 'a_app':(0.3,1.2,'NO DATA'), 'N_min':(5.,25.,'NO DATA'), 'p_f':(0.01,0.4,'NO DATA (log-uniform)'),
 'h_proj':(0.0,0.03,'SCENARIO (admin choice); latest observed net closure 0.46%/yr'), 'f_form':(0.0,0.004,'NO DATA (observed C is net)'),
 'theta_z':(0.0,0.4,'NO DATA'), 'theta_x':(0.0,0.3,'NO DATA'), 'w_age':(0.0,1.5,'NO DATA'), 'p_eld':(0.1,0.5,'NO DATA'), 'gam_g':(0.3,1.2,'NO DATA'),
 'AI_loss':(0.0,1.0,'NO DATA on effect size; 3% CEFE-AI rating is not a conversion effect'),
 't_ai':(9.0,16.0,'NO DATA'), 'w_ai':(0.7,5.0,'NO DATA'), 'd_edu':(0.0,0.5,'NO DATA (policy unspecified)'), 't_edu':(10.,13.,'NO DATA'),
 'd_aiy':(0.0,0.5,'NO DATA'), 'd_thr':(0.0,0.25,'NO DATA'), 'ai_int':(0.0,1.5,'NO DATA'),
 'z_cov':(0.0,0.12,'NO DATA'), 'c_cov':(0.2,0.8,'NO DATA (2020-22 baptism dip unverified)'),
 'mu_X':(0.006,0.014,'NO DATA (ex-JW stock mortality)'),
 'd_rho':(-0.035,0.035,'NO DATA (per-capita baptism-propensity drift 2015-25; solved from verified B ratio)'),
 'rho1_extra':(0.0,0.9,'NO DATA (definition drift in publisher counting)'), 'd_g':(-0.02,0.05,'NO DATA (drift in Memorial guests)'),
}

def sample_params(rng, hyp='H1'):
    P = {k:rng.uniform(v[0],v[1]) for k,v in PRIORS.items()}
    P['p_f']=float(np.exp(rng.uniform(np.log(0.01),np.log(0.4))))
    P['E_min'] = 3 if rng.random()<0.6 else 2
    w = rng.dirichlet([2.0,2.0,1.5]); P['wf'],P['wc'],P['wn']=w
    P['hyp']=hyp
    if hyp=='H0':   # no definitional drift at all
        P['rho1']=P['rho0']; P['d_g']=0.0
    else:
        P['rho1']=P['rho0']+P['rho1_extra']*(1-P['rho0'])
    P['seed']=int(rng.integers(1,2**31-1))
    return P

# ---------------- static pieces ----------------
def build_static(P):
    st={}
    qm=np.minimum(1.0,P['m_mort']*QM[AGES]); qf=np.minimum(1.0,P['m_mort']*QF[AGES])
    st['qd']=np.vstack([qf,qm])                                   # (2,NA) s=0 F, s=1 M
    st['qk']=np.minimum(1.0,P['m_mort']*0.5*(QM[:KA]+QF[:KA]))
    st['tau']=TAU
    ap=np.arange(KA)
    st['hb']=P['a_b']*np.exp(-0.5*((ap-15)/3.0)**2)*(ap>=10)
    st['hl']=P['a_l']*np.exp(-0.5*((ap-17)/4.0)**2)*(ap>=8)
    tot=st['hb']+st['hl']; sc=np.minimum(1,0.95/np.maximum(tot,1e-9)); st['hb']*=sc; st['hl']*=sc
    prof=np.where(AGES<30,1.0,np.where(AGES<60,1.0-0.65*(AGES-30)/30.0,0.35-0.1*(AGES-60)/40.0)); st['prof']=prof
    st['fb_base']=P['f0']+P['f_inc']*np.clip((AGES-70)/25.0,0,1)
    st['asfr']=np.zeros(NA); fa=np.arange(18,45); w=1.0-np.abs(fa-29)/12.0; w=np.clip(w,0.05,None); st['asfr'][fa-12]=w/w.sum()
    cw=np.zeros(NA); ca=np.arange(18,61); w=1.0-np.abs(ca-30)/32.0; cw[ca-12]=w/w.sum(); st['convage']=cw; st['convidx']=np.nonzero(cw)[0]
    D=np.zeros((2,NA)); elig=(AGES>=25)&(AGES<=75); D[1]=P['Delta0']*(1+P['om_e']*P['p_e']*elig); D[0]=P['Delta0']
    st['D']=D; st['qD']=np.stack([np.zeros((2,NA)),D])            # (2 q,2 s,NA)
    wa=np.exp(P['w_age']*(AGES-50)/30.0); st['w_age']=wa
    st['g']=beta_bins(P['mu_tau'],P['kap_tau'],P['p_never'])
    kd=0.5*(QM+QF)*P['m_mort']
    st['kdeath']=np.array([0.5*kd[min(a+25,100)]+0.5*kd[a] for a in AGES])
    return st

def init_state(P,st):
    E0=P['alpha15']*OBS['M15']
    br=np.zeros(NA)
    for (lo,hi,wt) in [(18,29,.15),(30,49,.34),(50,64,.29)]:
        n=hi-lo+1; br[lo-12:hi-12+1]=wt/n
    surv=np.cumprod(np.append(1,1-0.5*(QM[65:100]+QF[65:100])))[:36]; br[65-12:]=0.23*surv/surv.sum()
    br=br/br.sum()
    a_dist=br*(1-P['teen0']); a_dist[:6]=P['teen0']/6      # ages 12-17 teens
    sexw=np.array([0.65,0.35])
    S={}
    E=np.zeros((2,2,NA,K+1)); xe0=None
    S['kin_in']=np.full(NA,P['k_kin']); S['kin_out']=P['k_kin']*P['r_out0']*0.35*np.ones(NA)   # 35% born-in (Pew 2014: 65% converts)
    Z0=P['zeta0']*E0; zd=a_dist*np.exp(0.015*(AGES-50)); zd/=zd.sum()
    Xp0=P['lam_pre']*E0
    Etot=E0; Ztot=Z0
    xfam=P['s_att']*S['kin_out']/(S['kin_in']+P['s_att']*S['kin_out'])
    xcong=Ztot/(Etot+Ztot); xnat=Xp0/(Xp0+Etot+Ztot)
    xeff=P['wf']*xfam+P['wc']*xcong+P['wn']*xnat
    for s in (0,1):
        for ai in range(NA):
            m=(st['tau']>xeff[ai]).astype(float)       # survivors: thresholds above initial exposure
            g=st['g']*m
            if g.sum()<=0: g=np.zeros(K+1); g[K]=1.0
            E[0,s,ai,:]=E0*sexw[s]*a_dist[ai]*g/g.sum()
    S['E']=E; S['Z']=np.vstack([Z0*sexw[0]*zd,Z0*sexw[1]*zd]); S['Xp']=Xp0
    # children (steady-state cohorts)
    Wf=E[:,0,:,:].sum(axis=(0,2))
    births0=P['TFR']*np.sum(Wf*st['asfr'])
    Kd=np.zeros(KA); Kd[0]=births0
    for a in range(KA-1): Kd[a+1]=Kd[a]*(1-st['qk'][a])*(1-st['hb'][a]-st['hl'][a])
    S['Kd']=Kd; P['B_fam0']=float(np.sum(Kd*(1-st['qk'])*st['hb']))
    cr=(xeff[None,None,:,None]>=P['zeta_priv']*st['tau'][None,None,None,:])
    pim0=float((E*cr).sum()/E.sum()); P['pim0']=pim0
    P['rho_c']=(OBS['B15']-P['B_fam0'])/(E0*(1-pim0)); P['infeas']= 'bfam' if P['rho_c']<0 else None
    G0=OBS['M15']-(E0+P['m_Z']*Z0+P['m_K']*Kd.sum()+P['m_X']*Xp0)
    P['gamma_g0']=G0/(E0+Z0)
    S['xrec']=np.array([0.0,0.0,0.0]); S['hbar_out']=0.02
    # congregations
    rng=np.random.default_rng(P['seed']); nbar=E0/OBS['C15']
    z1=rng.standard_normal(NC); z2=rng.standard_normal(NC)
    n=np.exp(P['sig_n']*z1); n=n/n.mean()*nbar; n=np.maximum(n,1.05*P['N_min']); n=n/n.mean()*nbar; n=np.maximum(n,1.02*P['N_min'])
    m=np.exp(-P['rho_sa']*P['sig_m']*z1+np.sqrt(1-P['rho_sa']**2)*P['sig_m']*z2); m=m/np.sum(n*m)*np.sum(n)
    e=(P['E_min']+rng.poisson(np.maximum(0.5,P['eps_e']*n/100.0-P['E_min']+0.5))).astype(float)   # 2015: every existing congregation met quorum (assumption)
    S['cong']=dict(n=n,e=e,m=m,alive=np.ones(NC,bool),nbar=nbar,wt=OBS['C15']/NC,cumF=0.0)
    S['rng']=rng; S['E0']=E0
    return S

def cov_f(t): return 1.0 if t not in (5,6) else 0.0
def active(sw,name,t): return True if t<10 else bool(sw.get(name,True))

def step(S,P,st,t,sw,rec):
    E,Z,Kd=S['E'],S['Z'],S['Kd']; rng=S['rng']; c=S['cong']
    Et=E.sum(); Zt=Z.sum(); Kt=Kd.sum()
    xcong=(Zt+S['xrec'].sum())/(Et+Zt+S['xrec'].sum()); xnat=S['Xp']/(S['Xp']+Et+Zt)
    xfam=P['s_att']*S['kin_out']/(S['kin_in']+P['s_att']*S['kin_out']+1e-12)
    xeff=P['wf']*xfam+P['wc']*xcong+P['wn']*xnat
    thr=st['tau'][None,None,None,:]-st['qD'][:,:,:,None]
    cross=(xeff[None,None,:,None]>=thr)
    pim=(xeff[None,None,:,None]>=P['zeta_priv']*thr)&(~cross)
    pim_share=float((E*pim).sum()/Et)
    S_ai=S_ai_f(t,P['t_ai'],P['w_ai']); S_ed=S_logit(t,P['t_edu'],0.8)
    a_cas=active(sw,'casc',t); a_clo=active(sw,'clos',t)
    # deaths
    E0s=E.sum(); E=E*(1-st['qd'])[None,:,:,None]; D_E=E0s-E.sum()
    Zb=Z.sum(); Z=Z*(1-st['qd']); D_Z=Zb-Z.sum()
    # threshold cascade
    ce=P['eta']*E*cross if a_cas else np.zeros_like(E); E=E-ce
    # idiosyncratic exits
    aiint=P['ai_int']*S_ai*(AGES<35) if active(sw,'aiint',t) else 0.0
    hi=np.clip(P['H_idio']*st['prof']*(1+aiint),0,0.9); idio=E*hi[None,None,:,None]; E=E-idio
    # fade E->Z
    covf=(P['z_cov']/2.0) if t in (5,6) else 0.0
    pf=np.clip(st['fb_base'][None,None,:,None]*(1+P['gam_p']*pim)+P['f_q']*np.array([0,1.])[:,None,None,None]+covf,0,0.9)
    fade=E*pf; E=E-fade
    leave=ce+idio; leave_sa=leave.sum(axis=(0,3))               # (2,NA)
    to_Z=P['phi_Z']*leave_sa+fade.sum(axis=(0,3)); to_X=(1-P['phi_Z'])*leave_sa.sum()
    # Z dynamics
    zx=Z*P['h_ZX']; ze=Z*P['h_ZE']; Z=Z-zx-ze+to_Z; Xflow=to_X+zx.sum()
    g_adult=st['g']
    mu_e=max(0.05,P['mu_tau']-(P['d_thr']*S_ai if active(sw,'aithr',t) else 0.0))
    g_youth=beta_bins(mu_e,P['kap_tau'],P['p_never'])
    ret_add=np.zeros((2,NA,K+1)); ret_add[:,:,:]=ze[:,:,None]*g_adult[None,None,:]
    # children
    Kd=Kd*(1-st['qk'])
    eff_y=1-(1-(P['d_edu']*S_ed if active(sw,'edu',t) else 0.0))*(1-(P['d_aiy']*S_ai if active(sw,'aiy',t) else 0.0))
    fpro=(1+P['d_rho'])**min(t,10)
    hb=np.minimum(0.9,st['hb']*(1-eff_y)*fpro); hl=np.minimum(0.95-hb,st['hl']*(1+2*eff_y))
    nb=Kd*hb; nl=Kd*hl; Kd_after=Kd-nb-nl
    kids_to_X=nl.sum()+Kd_after[KA-1]
    Kn=np.zeros(KA); Kn[1:]=Kd_after[:-1]
    births=P['TFR']*np.sum(E[:,0].sum(axis=(0,2))*st['asfr']); Kn[0]=births
    # conversions
    funnel=1-P['AI_loss']*S_ai if active(sw,'aiconv',t) else 1.0
    covc=(1-P['c_cov']) if t in (5,6,7) else 1.0
    Bconv=P['rho_c']*Et*(1-pim_share)*funnel*covc*fpro
    Bfam=nb.sum()
    # national flows for congregation module
    Lnat=D_E+leave.sum()+fade.sum(); Gnat=Bfam+Bconv+ze.sum()
    dshare=D_E/max(Lnat,1e-9)
    hclose=0.0
    if a_clo:
        n,e,m,alive=c['n'],c['e'],c['m'],c['alive']; wt=c['wt']
        wl=n*(dshare*m+(1-dshare))*alive; loss=Lnat*wl/wl.sum()/wt
        wg=n*m**(-P['gam_g'])*alive; gain=Gnat*wg/wg.sum()/wt
        n=np.maximum(0.05,n-loss+gain)*alive
        nbar=c['nbar']; eref=P['eps_e']*nbar/100.0; lref=nbar/max(eref,1e-9)
        hl_=P['h_e']*m*(1+P['b_burn']*np.maximum(0,(n/np.maximum(e,1))/lref-1))
        e=e-rng.binomial(e.astype(int),1-np.exp(-hl_))+rng.poisson(P['kap_app']*P['h_e']*eref*(n/nbar)/m**P['a_app']*alive)
        e=e*alive
        qf=alive&((e<P['E_min'])|(n<P['N_min']))
        forced=qf&(rng.random(NC)<P['p_f'])
        hp=P['H_pol']*(0.15+np.exp(-0.5*((t-3)/1.3)**2)) if t<10 else P['h_proj']
        kk=hp*alive.sum(); kk=int(np.floor(kk)+(rng.random()<kk-np.floor(kk)))
        disc=np.zeros(NC,bool)
        if kk>0:
            risk=np.maximum(0,P['E_min']-e)*1000+np.maximum(0,nbar-n); risk[~alive|forced]=-1
            idx=np.argpartition(-risk,min(kk,NC-1))[:kk]; idx=idx[risk[idx]>=0]; disc[idx]=True
        dis=forced|disc
        if dis.any():
            Dm=n[dis].sum()*wt; tot=n[alive].sum()*wt; hclose=Dm/tot
            alive2=alive&~dis; tr=(1-P['theta_z']-P['theta_x'])*Dm
            if alive2.any():
                sh=n*alive2; sh=sh/sh.sum(); n=n+tr/wt*sh
                em=int(e[dis].sum()*(1-P['p_eld']))
                if em>0: e=e+rng.multinomial(em,sh)
            n=n*alive2; e=e*alive2; c['alive']=alive2
        c['n'],c['e']=n,e
    c['cumF']+=P['f_form']*OBS['C15']
    # apply closures to members
    if hclose>0:
        pd=hclose*st['w_age']; pd=pd/((E.sum(axis=(0,1,3))*st['w_age']).sum()/E.sum()); pd=np.clip(pd,0,0.95)
        Dm_=E*pd[None,None,:,None]; E=E-Dm_
        Z=Z+P['theta_z']*Dm_.sum(axis=(0,3)); Xflow+=P['theta_x']*Dm_.sum()
        E[1]+=(1-P['theta_z']-P['theta_x'])*Dm_.sum(axis=0)
    # shock recovery
    rr=1.0/P['T_rec']; mv=E[1]*rr; E[1]-=mv; E[0]+=mv
    # aging + entrants
    En=np.zeros_like(E); En[:,:,1:,:]=E[:,:,:-1,:]; Zn=np.zeros_like(Z); Zn[:,1:]=Z[:,:-1]
    Zn[:,0]=Z[:,0]*0   # age-12 slot refilled only by entrants/closure placement
    kin_in,kin_out=S['kin_in'],S['kin_out']
    hbar=S['hbar_out']; ki=kin_in*(1-hbar-st['kdeath'])+kin_in*(births/(Et+Zt)); ko=kin_out*(1-st['kdeath'])+kin_in*hbar
    ki=np.maximum(ki,0.05); 
    kin_in_n=np.empty_like(ki); kin_out_n=np.empty_like(ko); kin_in_n[1:]=ki[:-1]; kin_out_n[1:]=ko[:-1]; kin_in_n[0]=ki[0]; kin_out_n[0]=ko[0]
    Nold=En.sum(axis=(0,1,3))
    # family entrants at age a+1
    ent=np.zeros((2,NA,K+1)); newN=np.zeros(NA); newko=np.zeros(NA); newki=np.zeros(NA)
    af=np.arange(10,KA); aif=np.clip(af+1,12,100)-12; srcf=np.minimum(af+25,100)-12
    for s_ in (0,1): np.add.at(ent[s_],aif,0.5*nb[af][:,None]*g_youth[None,:])
    np.add.at(newN,aif,nb[af]); np.add.at(newko,aif,nb[af]*ko[srcf]); np.add.at(newki,aif,nb[af]*ki[srcf])
    ca=st['convage']; fcF=0.65; nzi=st['convidx']; aic=np.minimum(nzi+1,NA-1); amt=Bconv*ca[nzi]
    np.add.at(ent[0],aic,fcF*amt[:,None]*g_adult[None,:]); np.add.at(ent[1],aic,(1-fcF)*amt[:,None]*g_adult[None,:])
    np.add.at(newN,aic,amt); np.add.at(newki,aic,amt*2.0)
    En[0]+=ent+ret_add   # q=0 entrants
    tot=Nold+newN
    ok=tot>0
    kin_out_n[ok]=(Nold[ok]*kin_out_n[ok]+newko[ok])/tot[ok]; kin_in_n[ok]=(Nold[ok]*kin_in_n[ok]+newki[ok])/tot[ok]
    S['kin_in'],S['kin_out']=kin_in_n,kin_out_n
    S['E']=En; S['Z']=Zn; S['Kd']=Kn; S['Xp']=S['Xp']*(1-P['mu_X'])+Xflow+kids_to_X
    S['xrec']=np.append(S['xrec'][1:],Xflow+kids_to_X)
    S['hbar_out']=float((Xflow+kids_to_X+0.5*(to_Z.sum()))/(Et+Zt+Kt))
    if rec is not None:
        rec['B'].append(Bfam+Bconv); rec['Bfam'].append(Bfam); rec['pim'].append(pim_share); rec['hclose'].append(hclose)
        rec['flows'].append(dict(D=D_E,casc=ce.sum(),idio=idio.sum(),fade=fade.sum(),clos=hclose*Et,Zin=to_Z.sum(),Xin=Xflow,ent=Bfam+Bconv+ze.sum()))
    return S

def observe(S,P,t):
    E=S['E'].sum(); Z=S['Z'].sum(); K_=S['Kd'].sum(); X=S['Xp']
    rho=P['rho0']+(P['rho1']-P['rho0'])*np.clip((t-4)/5.0,0,1)       # definition drift ramps 2019-2024
    gam=P['gamma_g0']*(1+P['d_g'])**t
    Prep=E+rho*Z
    M=E+P['m_Z']*Z+P['m_K']*K_+P['m_X']*X+gam*(E+Z)
    C=S['cong']['alive'].sum()*S['cong']['wt']+S['cong']['cumF']
    return dict(E=E,Z=Z,K=K_,X=X,Prep=Prep,M=M,C=C)

def simulate(P,T=30,sw=None,full=True):
    sw=sw or {}
    st=build_static(P); S=init_state(P,st)
    if 'rho_c_fix' in P: P['rho_c']=P['rho_c_fix']
    P.setdefault('H_idio',0.02); P.setdefault('H_pol',0.05); P.setdefault('mu_X',0.01)
    rec=dict(B=[],Bfam=[],pim=[],hclose=[],flows=[]) if full else dict(B=[],Bfam=[],pim=[],hclose=[],flows=[])
    obs=[observe(S,P,0)]
    for t in range(T):
        step(S,P,st,t,sw,rec); obs.append(observe(S,P,t+1))
    out={k:np.array([o[k] for o in obs]) for k in obs[0]}
    out['B']=np.array(rec['B']); out['pim']=np.array(rec['pim']); out['hclose']=np.array(rec['hclose']); out['Bfam']=np.array(rec['Bfam']); out['flows']=rec['flows']
    return out
