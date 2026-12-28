"""Sensor-only controllers for run.py. Each returns [4 hip rad, 4 wheel m/s].
Use make(name, speed) per episode. Local regulator assumes rolling four-point
support. This version covers classical control only.
"""
from functools import lru_cache
import math

import mujoco as mj
import numpy as np

from plant import Plant, RIDE, DT, LINK, NEUTRAL

J = -2*LINK*math.cos(RIDE)  # wheel rise per radian at ride
MPC_N = 10
MPC_DT = .020
MPC_BOUND = math.radians(4.)


def reduced():
    # Fixed nominal design; an experimental change to the plant does not
    # give the controller advance knowledge of e.g. actual friction or lag.
    sim = Plant('stand')
    m,d = sim.m,sim.d
    full = np.empty((m.nv,m.nv))
    mj.mj_fullM(m,d,full)
    xy = (d.xpos[sim.wheels]-d.xpos[sim.base]) @ d.xmat[sim.base].reshape(3,3)
    # dz_i = heave + y_i*pitch + x_i*roll; dz_i + J*dq_i = 0.
    H = -np.column_stack((np.ones(4),xy[:,1],xy[:,0]))/J
    T = np.zeros((m.nv,3))
    T[2,0],T[3,1],T[4,2] = 1.,1.,-1.
    T[0,1],T[1,2] = d.qpos[2],-d.qpos[2]  # rolling pivot at contact
    T[sim.h],T[sim.k],T[sim.w] = H,-2*H,H
    M = T.T@full@T
    kp,kd = 350.,16.
    K = kp*H.T@H
    C = kd*H.T@H + T.T@(m.dof_damping[:,None]*T)
    A = np.zeros((6,6))
    A[:3,3:] = np.eye(3)
    A[3:] = -np.linalg.solve(M,np.hstack((K,C)))
    B = np.zeros((6,4))
    B[3:] = np.linalg.solve(M,kp*H.T)
    return A,B


@lru_cache(None)
def design(period):
    A,B = reduced()
    # ZOH discretization by the converged exponential series of the augmented matrix.
    D = np.zeros((10,10))
    D[:6] = period*np.hstack((A,B))
    E = term = np.eye(10)
    for i in range(1,50):
        term = (term@D)/i
        E = E + term
        if abs(term).max()<1e-16:
            break
    A,B = E[:6,:6],E[:6,6:]
    Q = np.diag(1./np.square([.025,.024,.024,.25,.24,.24]))
    R = np.eye(4)/math.radians(5.)**2
    P = Q.copy()
    for _ in range(5000):
        K = np.linalg.solve(R+B.T@P@B,B.T@P@A)
        nxt = Q+A.T@P@(A-B@K)
        if np.linalg.norm(nxt-P)<1e-12*np.linalg.norm(nxt):
            break
        P = .5*(nxt+nxt.T)
    else:
        raise ArithmeticError('Riccati solve failed.')
    if abs(np.linalg.eigvals(A-B@K)).max()>=1:
        raise ArithmeticError('Unstable nominal closed loop.')
    return A,B,Q,R,P,K


def estimate(obs):
    return np.array([-J*np.mean(obs.q-RIDE), *obs.tilt(), -J*obs.dq.mean(),
                     obs.gyro[0],-obs.gyro[1]])


class Fixed:
    def __init__(self,speed):
        self.speed = speed

    def correct(self,x):
        return np.zeros(4)

    def __call__(self,obs):
        if not obs.valid:
            return NEUTRAL.copy()
        return np.concatenate((RIDE+self.correct(estimate(obs)),np.full(4,self.speed)))


class LQR(Fixed):
    def __init__(self,speed):
        super().__init__(speed)
        self.gain = design(DT)[-1]

    def correct(self,x):
        return -self.gain@x


class MPC(Fixed):
    """Receding-horizon QP with box constraints on all four target offsets."""
    def __init__(self,speed):
        super().__init__(speed)
        A,B,Q,R,P,_ = design(MPC_DT)
        n = MPC_N
        # x_(k+1)=Sx0+Gu. Use a Riccati terminal cost.
        S = np.eye(6)
        G = np.zeros((6,4*n))
        H = np.kron(np.eye(n),R)
        F = np.zeros((4*n,6))
        for k in range(n):
            S,G = A@S,A@G
            G[:,4*k:4*k+4] = B
            cost = P if k==n-1 else Q
            H += G.T@cost@G
            F += G.T@cost@S
        self.H,self.F = H,F
        self.free = -np.linalg.solve(H,F)
        lo,hi = np.linalg.eigvalsh(H)[[0,-1]]
        self.rate = 1./hi
        self.beta = (math.sqrt(hi)-math.sqrt(lo))/(math.sqrt(hi)+math.sqrt(lo))
        self.active = self.iterations = 0
        self.residual = 0.

    def correct(self,x):
        u = self.free@x
        b = MPC_BOUND
        if abs(u).max()<=b:
            return u[:4]
        self.active += 1
        f = self.F@x
        y = u = np.clip(u,-b,b)
        for i in range(200):
            nxt = np.clip(y-self.rate*(self.H@y+f),-b,b)
            if abs(nxt-u).max()<1e-8:
                err = abs(nxt-np.clip(nxt-self.rate*(self.H@nxt+f),-b,b)).max()
                if err<1e-8:
                    self.residual = max(self.residual,float(err))
                    self.iterations = max(self.iterations,i+1)
                    return nxt[:4]
            y = nxt+self.beta*(nxt-u)
            u = nxt
        raise ArithmeticError('MPC did not converge.')


def make(name,speed):
    return {'fixed':Fixed,'lqr':LQR,'mpc':MPC}[name](speed)
