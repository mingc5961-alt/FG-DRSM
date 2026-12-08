"""Position-only irregular-grid IMM of a Cartesian CV KF and a signed-turn-rate EKF."""
import numpy as np
from scipy.special import softmax

# The archived position KF used unit observation variance and q=1 m²/s³.
POSITION_R = np.eye(3)
ACCEL_Q = 1.
TURN_Q = .03**2
TURN_STD = .18
MODE_RATE = .04


def transition(x, dt, turning):
    """Exact constant signed-rate horizontal motion, constant vertical speed and EKF Jacobian."""
    w = x[6] if turning else 0.
    a = w * dt
    co, si = np.cos(a), np.sin(a)
    if abs(a) < 1e-4:
        s = 1 - a*a/6 + a**4/120
        c = a/2 - a**3/24 + a**5/720
        ds = -a/3 + a**3/30
        dc = .5 - a*a/8 + a**4/144
    else:
        s, c = si/a, (1-co)/a
        ds, dc = (a*co-si)/(a*a), (a*si-(1-co))/(a*a)
    step = dt*np.array([[s,-c],[c,s]])
    rot = np.array([[co,-si],[si,co]])
    y = x.copy()
    y[:2] += step @ x[3:5]
    y[2] += dt*x[5]
    y[3:5] = rot @ x[3:5]
    y[6] = w
    F = np.eye(7)
    F[:2,3:5], F[2,5], F[3:5,3:5] = step, dt, rot
    if turning:
        F[:2,6] = dt*dt*np.array([[ds,-dc],[dc,ds]]) @ x[3:5]
        F[3:5,6] = dt*np.array([[-si,-co],[co,-si]]) @ x[3:5]
    else:
        F[6,6] = 0.
    return y,F


def moment(x,p,w):
    m=w @ x
    d=x-m
    v=np.einsum('n,nij->ij',w,p+d[:,:,None]*d[:,None,:])
    return m,(v+v.T)/2


def predict(x,p,w,dt):
    stay=(1+np.exp(-2*MODE_RATE*dt))/2
    weights=w[:,None]*np.array([[stay,1-stay],[1-stay,stay]])
    prior=weights.sum(axis=0)
    noise=np.zeros((7,7))
    noise[:3,:3]=np.eye(3)*ACCEL_Q*dt**3/3
    noise[:3,3:6]=noise[3:6,:3]=np.eye(3)*ACCEL_Q*dt**2/2
    noise[3:6,3:6]=np.eye(3)*ACCEL_Q*dt
    means=[];covs=[]
    for j in range(2):
        m,v=moment(x,p,weights[:,j]/prior[j])
        a,F=transition(m,dt,bool(j))
        v=F@v@F.T+noise
        v[6,6]+= TURN_Q*dt if j else 1e-12
        means.append(a);covs.append((v+v.T)/2)
    return np.stack(means),np.stack(covs),prior


def paths3(t,xyz,uid):
    """Forecast exactly three seconds from each paid fix using only that aircraft's prefix."""
    means=np.empty_like(xyz,dtype=float);cov=np.empty((len(t),3,3));ct=np.empty(len(t))
    for u in np.unique(uid):
        previous=None
        for i in np.flatnonzero(uid==u):
            if previous is None:
                x=np.tile(np.r_[xyz[i],np.zeros(4)],(2,1))
                p=np.tile(np.diag([1.,1.,1.,100.,100.,100.,TURN_STD**2]),(2,1,1))
                p[0,6,6]=1e-12
                w=np.array([.8,.2])
            else:
                dt=t[i]-previous
                assert dt>0
                x,p,w=predict(x,p,w,dt)
                ll=[]
                for j in range(2):
                    innovation=xyz[i]-x[j,:3]
                    S=p[j,:3,:3]+POSITION_R
                    K=np.linalg.solve(S,p[j,:3,:]).T
                    x[j]+=K@innovation
                    J=np.eye(7);J[:,:3]-=K
                    p[j]=J@p[j]@J.T+K@POSITION_R@K.T
                    ll.append(-.5*(np.linalg.slogdet(S)[1]+innovation@np.linalg.solve(S,innovation)))
                w=softmax(np.log(np.maximum(w,1e-300))+ll)
            fx,fp,fw=predict(x,p,w,3.)
            m,v=moment(fx,fp,fw)
            means[i],cov[i],ct[i]=m[:3],v[:3,:3],w[1]
            previous=t[i]
    return means,cov,ct
