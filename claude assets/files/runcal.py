import sys,time,pickle,os; sys.path.insert(0,'/home/claude')
import numpy as np, jwmodel as J, calib as C
from collections import Counter
rows=pickle.load(open('/home/claude/screen2.pkl','rb'))
feas=rows
st=pickle.load(open('/home/claude/runstate.pkl','rb')) if os.path.exists('/home/claude/runstate.pkl') else dict(i=0,acc=[],cnt=Counter())
t0=time.time()
while st['i']<len(feas) and time.time()-t0<float(sys.argv[1]):
    P=dict(feas[st['i']]); st['i']+=1
    ok,msg=C.calibrate(P); st['cnt'][(P['hyp'],msg)]+=1
    if ok: st['acc'].append(P)
pickle.dump(st,open('/home/claude/runstate.pkl','wb'))
print("processed",st['i'],"of",len(feas),"accepted",len(st['acc']),"time %.0f"%(time.time()-t0))
for k,v in sorted(st['cnt'].items(),key=lambda x:-x[1]): print(k,v)
