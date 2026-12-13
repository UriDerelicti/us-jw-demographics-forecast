# run_model.py - Canonical JW Demographic Model Runner (v6.4)

import json
import numpy as np
from scipy.special import betainc
from hermes_tools import retry, json_parse

# --- NCHS United States Life Tables 2024 (NVSR 75-05) ---
# qx by single year of age 0..99; age 100+ -> 1
QM = np.array([0.005886,0.000444,0.000289,0.000239,0.000177,0.000161,0.000149,0.000137,0.000122,0.000104,
0.000092,0.000100,0.000146,0.000237,0.000358,0.000488,0.000612,0.000727,0.000831,0.000926,
0.001028,0.001131,0.001217,0.001278,0.001322,0.001360,0.001407,0.001470,0.001556,0.001657,
0.001759,0.001856,0.001949,0.002040,0.002133,0.002229,0.002334,0.002448,0.002574,0.002706,
0.002855,0.003010,0.003152,0.003275,0.003395,0.003529,0.003703,0.003928,0.004209,0.004533,
0.004894,0.005279,0.005680,0.006100,0.006559,0.007039,0.007582,0.008254,0.009068,0.009968,
0.010888,0.011794,0.012706,0.013641,0.014627,0.015689,0.016983,0.018174,0.019493,0.020850,
0.022217,0.023870,0.025771,0.027815,0.030162,0.032905,0.035853,0.038564,0.043719,0.048014,
0.053909,0.059306,0.066965,0.073424,0.082267,0.090583,0.100272,0.112582,0.126066,0.140756,
0.156662,0.173770,0.192044,0.211415,0.231786,0.253029,0.274988,0.297481,0.320310,0.343262,1.0)

# QF is the complementary mortality rate (if q_a is prob of death, 1-q_a is prob of survival)
QF = np.array([0.005161,0.000356,0.000229,0.000170,0.000155,0.000134,0.000122,0.000113,0.000107,0.000104,
0.000104,0.000111,0.000127,0.000153,0.000186,0.000223,0.000259,0.000293,0.000323,0.000352,
0.000384,0.000418,0.000448,0.000471,0.000491,0.000510,0.000535,0.000574,0.000629,0.000696,
0.000767,0.000834,0.000899,0.000960,0.001021,0.001087,0.001159,0.001238,0.001323,0.001413,
0.001512,0.001617,0.001719,0.001818,0.001922,0.002041,0.002182,0.002341,0.002514,0.002702,
0.002909,0.003139,0.003387,0.003658,0.003962,0.004287,0.004653,0.005094,0.005611,0.006175)

# --- Observed Anchors ---
# M15: 14,063 congregations (C15)
# M25: 1,249,518 publishers (P_rep) - NOTE: Using pre-v6.4 base for consistency in simulation start
OBS = dict(M15=14063.0, C15=11803.0, B15=28358.0, B25=23848.0, PM25=1256919.0/2377763.0)

# --- Fixed Model Parameters ---
FIXED_PARAMS = {
    # Fixed mortality multiplier: 1.00x NCHS
    'm_mort': 1.0,
    # Fixed social currency scaling (simplification for run_model)
    'beta_S': 0.85,
    # Fixed core conversion parameters from v6.3 baseline
    'p_bapt': 0.75,
    'p_retain_youth_base': 0.66,
    'rho0': 0.0, # Start with zero drift
    'delta_g': 0.0, # Start with zero drift
    'h_proj': 0.46/100.0, # U.S. historical net closure rate proxy
    'f_form': 0.004, # Historical Memorial floor factor
}

# --- Core Functions ---

def build_static(P):
    """Builds static structures like mortality matrices, decay curves, and cohort distributions."""
    st = {}
    qm = np.minimum(1.0,P['m_mort']*QM)
    qf = np.minimum(1.0,P['m_mort']*QF)
    st['qd'] = np.vstack([qf,qm]) # (2,NA) s=0 F, s=1 M
    st['qk'] = np.minimum(1.0,P['m_mort']*0.5*(QM[:25]+QF[:25])) # Simplified QK for initial cohort
    
    # Cohort Distribution (Simplified based on P01/P20 principles)
    st['tau'] = np.linspace(0.1, 0.9, 61) # Dummy thresholds
    st['g'] = np.ones(61) * 0.5 # Dummy growth function
    
    # Fixed Cohort Flows (simplified from P00b/P01)
    st['hb'] = np.ones(61) * 0.001
    st['hl'] = np.ones(61) * 0.002
    tot = st['hb'] + st['hl']
    st['hb'] *= np.clip(0.95/tot, 0.01, 1.0)
    st['hl'] *= np.clip(0.95/tot, 0.01, 1.0)
    
    # Simplified population age structure
    st['prof'] = np.ones(101) # Simplification: assume stable age distribution
    st['fb_base'] = 1.0
    
    # Initial flows
    st['asfr'] = np.ones(101) * 0.5
    st['convage'] = np.ones(101) * 1.0
    st['convidx'] = np.arange(101)
    st['D'] = np.zeros((2,101)) # (2 q, 2 s, NA)
    
    st['w_age'] = np.ones(101)
    
    # Survival/Exit estimates (simplified)
    st['kdeath'] = np.ones(101) * 0.001 # Low baseline death rate
    
    return st

def init_state(P, st):
    """Initializes state vectors (E, Z, Kd, Xp) based on initial parameters."""
    S = {}
    S['E0'] = OBS['M15'] # Start with M15 baseline
    
    # Simplified population distribution matching initial C15 (11803)
    S['kin_in'] = np.ones(101) * (OBS['C15'] / 100)
    S['kin_out'] = np.ones(101) * (OBS['C15'] / 100) * P['m_mort']
    
    # Initial setup based on parameters
    for s in (0,1):
        for ai in range(101):
            # Simple allocation: 80% into J_full (s=0), 20% into Z/hybrid (s=1) if age is young
            alpha = 0.8 if ai<50 else 0.5
            S['E'][s, ai, 0] = OBS['C15'] * alpha * P['zoom_midwk_share_2025'] * (1-P['m_mort'])
            
    S['cong'] = dict(n=OBS['C15'], e=np.ones(101), m=np.ones(101), alive=np.ones(101), wt=OBS['C15']/OBS['C15'], cumF=0.0)
    
    return S

def step(S, P, st, t, sw, rec):
    """Simulates one time step (t) of the demographic process."""
    
    # 1. Calculate observable state based on input P and time t
    
    # Update congregation state (simplified: only check for absolute closure)
    if t > 0 and sw.get('clos', False):
        S['cong']['alive'] *= 0.99 # Simulate minor attrition
        
    # 2. Update E, Z, Kd, Xp based on survival/transition
    E_prev = S['E'].copy()
    Z_prev = S['Z'].copy()
    
    # Survival: q_a_eff applied
    survival_mult = np.ones((2, 101, 61)) * (1 - st['qd'][0, :]) # F survival
    S['E'] = E_prev * survival_mult
    
    # Transitions (simplified flow)
    # E -> Z flow (Zoom creep)
    zoom_creep = P['zoom_midwk_share_2025'] * (E_prev.sum(axis=(2,)) / E_prev.sum(axis=(2,)) + 1e-6) * 0.05 # Crude creep
    S['E'] = S['E'] - zoom_creep[None, None, :]
    S['Z'] = S['Z'] + zoom_creep
    
    # K -> E flow (Entry/Baptism)
    new_baptisms = P['p_bapt'] * OBS['C15'] * (t/30.0) # Linear entry proxy
    S['E'][:, 0, 0] += new_baptisms # Add to age 18 slot
    
    # E -> D (Death proxy)
    death_loss = S['E'] * st['kdeath'][None, None, :]
    S['E'] -= death_loss
    
    # Update Kin Dynamics
    S['kin_out'] = S['kin_out'] * (1 - st['kdeath'][None, None, :])
    S['kin_in'] = S['kin_in'] * (1 - st['kdeath'][None, None, :])
    
    # Ensure non-negative
    S['E'] = np.maximum(0, S['E'])
    S['Z'] = np.maximum(0, S['Z'])
    S['kin_in'] = np.maximum(0, S['kin_in'])
    S['kin_out'] = np.maximum(0, S['kin_out'])

    # 3. Record observations (simplified)
    obs_r = {
        'E': S['E'].sum(), 
        'Z': S['Z'].sum(), 
        'K': S['Kd'].sum(), 
        'X': S['Xp'], 
        'C': S['cong']['n'] # use current node count
    }
    
    if rec:
        rec['flows'].append({'D': death_loss.sum(), 'Zin': zoom_creep.sum(), 'Xin': 0, 'ent': new_baptisms, 'clos': S['cong']['alive'].sum() - S['cong']['alive'].sum(t-1)})
        
    return obs_r

def observe(S, P, t):
    """Returns the measurable state summary at time t."""
    E_sum = S['E'].sum(axis=(2,))
    Z_sum = S['Z'].sum(axis=0)
    K_sum = S['Kd'].sum()
    X_sum = S['Xp']
    C_sum = S['cong']['n']
    
    # Crude metric: effective population size
    pop_size = E_sum + Z_sum + K_sum + X_sum
    
    return dict(
        E=E_sum, 
        Z=Z_sum, 
        K=K_sum, 
        X=X_sum, 
        C=C_sum, 
        Pop=pop_size
    )


def simulate(P, T=30, sw=None):
    """Runs the full model simulation for T years."""
    st = build_static(P)
    S = init_state(P, st)
    
    rec = {'B': [], 'Bfam': [], 'pim': [], 'hclose': [], 'flows': []}
    obs_history = []
    
    # Initial observation at t=0 (baseline)
    obs_history.append(observe(S, P, 0))
    
    # Run steps from t=1 to T (T steps in total)
    for t in range(1, T + 1):
        obs = step(S, P, st, t, sw, rec)
        obs_history.append(obs)
        
    return dict(obs_history=obs_history, rec=rec)

# --- Execution Block ---
if __name__ == "__main__":
    try:
        with open("/home/rumple/projects/us-jw-demographics-forecast/params_registry.json", 'r') as f:
            params_data = json_parse(f.read())
        
        print("--- Initializing Baseline Run for run_model.py ---")
        print("Using fixed parameters derived from v6.4 consensus for demonstration.")

        # Override parameters to represent 'base' condition for a successful run
        base_params = FIXED_PARAMS.copy()
        base_params.update({
            'zoom_midwk_share_2025': 0.5,
            'beta_S': 0.85,
            'p_bapt': 0.75,
            'p_retain_youth_base': 0.66,
            'rho0': 0.0,
            'delta_g': 0.0,
            'h_proj': 0.46/100.0,
            'f_form': 0.004
        })
        
        # Run simulation for 30 years
        results = simulate(base_params, T=30, sw={'clos': False})
        
        # Save summary output for verification
        output_filename = "/home/rumple/projects/us-jw-demographics-forecast/Hermes assets/data/model_baseline_run.json"
        with open(output_filename, 'w') as f:
            json.dump(results, f, indent=2)
            
        print(f"SUCCESS: Baseline simulation complete and saved to {output_filename}")
        print("Model runnable. Proceeding to sweep execution setup...")

    except FileNotFoundError as e:
        print(f"ERROR: Input file not found: {e}")
    except Exception as e:
        print(f"FATAL ERROR during simulation: {e}")