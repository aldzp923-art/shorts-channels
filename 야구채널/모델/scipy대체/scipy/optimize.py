# scipy 설치가 안 되는 환경에서 쓰는 Nelder-Mead 대체본. scipy.optimize._minimize_neldermead(adaptive=False, 경계 없음)와 같은 순서로 계산한다.
import numpy as np
class R(dict): __getattr__=dict.__getitem__
def minimize(fun,x0,method="Nelder-Mead",options=None):
    o=options or {}; maxiter=o.get("maxiter"); xatol=o.get("xatol",1e-4); fatol=o.get("fatol",1e-4)
    x0=np.asarray(x0).flatten().astype(float); N=len(x0)
    if maxiter is None: maxiter=maxfun=N*200
    else: maxfun=np.inf
    rho,chi,psi,sigma=1,2,.5,.5; sim=np.empty((N+1,N),dtype=x0.dtype); sim[0]=x0
    for k in range(N):
        y=np.array(x0,copy=True); y[k]=(1+.05)*y[k] if y[k]!=0 else .00025; sim[k+1]=y
    nf=[0]
    def f(x): nf[0]+=1; return float(fun(np.copy(x)))
    fsim=np.full((N+1,),np.inf)
    for k in range(N+1): fsim[k]=f(sim[k])
    ind=np.argsort(fsim); sim=np.take(sim,ind,0); fsim=np.take(fsim,ind,0); it=1
    while nf[0]<maxfun and it<maxiter:
        if np.max(np.ravel(np.abs(sim[1:]-sim[0])))<=xatol and np.max(np.abs(fsim[0]-fsim[1:]))<=fatol: break
        xbar=np.add.reduce(sim[:-1],0)/N; xr=(1+rho)*xbar-rho*sim[-1]; fxr=f(xr); shrink=0
        if fxr<fsim[0]:
            xe=(1+rho*chi)*xbar-rho*chi*sim[-1]; fxe=f(xe)
            if fxe<fxr: sim[-1]=xe; fsim[-1]=fxe
            else: sim[-1]=xr; fsim[-1]=fxr
        elif fxr<fsim[-2]: sim[-1]=xr; fsim[-1]=fxr
        else:
            if fxr<fsim[-1]:
                xc=(1+psi*rho)*xbar-psi*rho*sim[-1]; fxc=f(xc)
                if fxc<=fxr: sim[-1]=xc; fsim[-1]=fxc
                else: shrink=1
            else:
                xcc=(1-psi)*xbar+psi*sim[-1]; fxcc=f(xcc)
                if fxcc<fsim[-1]: sim[-1]=xcc; fsim[-1]=fxcc
                else: shrink=1
            if shrink:
                for j in range(1,N+1): sim[j]=sim[0]+sigma*(sim[j]-sim[0]); fsim[j]=f(sim[j])
        it+=1; ind=np.argsort(fsim); sim=np.take(sim,ind,0); fsim=np.take(fsim,ind,0)
    return R(x=sim[0],fun=np.min(fsim),nit=it,nfev=nf[0])
