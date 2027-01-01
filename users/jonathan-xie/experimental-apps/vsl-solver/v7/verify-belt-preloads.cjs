/** Verify bulk shaft pretension, balanced span changes and six-body force peaks.
 * Run node verify-belt-preloads.cjs [app-directory] [snapshot.json].
 * Inputs actual V7 HTML, optional snapshot (mm,deg,kg,N,Nm); outputs assertions.
 * Read-only numerical equilibrium/sampling checks; no belt hardware rating.
 */
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict'),path=require('path');
const root=process.argv[2]||__dirname,html=fs.readFileSync(path.join(root,'v7-springlab.html'),'utf8');
const scripts=[...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/g)].filter(m=>!m[1].includes('src=')).map(m=>m[2]);
scripts.forEach(s=>new vm.Script(s));const c=vm.createContext({console});vm.runInContext(scripts.slice(0,2).join('\n'),c);
const {stat,peaks,kin}=vm.runInContext('({stat:VSLStatic,peaks:VSLFBDPeaks,kin:VSL})',c);let checks=0;
const near=(a,b,eps=1e-7)=>{assert(Math.abs(a-b)<eps,`${a} != ${b}`);checks++;};
for(const r2 of [20,40])for(const delta of [-4000,-600,0,600,4000]){
 const b=stat.belt([0,0],[300,0],40,r2,1,delta,3000,'ab'),h=Math.sqrt(1-((40-r2)/300)**2);
 near(b.U-b.L,delta);near(b.Mright,r2*delta/1000);assert(b.U>=0&&b.L>=0);checks++;
 if(!b.slack){near(b.U+b.L,3000/h);near(b.U,3000/(2*h)+delta/2);}
 else{near(Math.min(b.U,b.L),0);near(Math.max(b.U,b.L),Math.abs(delta));}
 if(delta===0)near(stat.norm(b.Fleft),3000);
}
let p=process.argv[3]?JSON.parse(fs.readFileSync(process.argv[3],'utf8')).parameters:{...stat.defaults,Tab0:3130,Tcd0:715,Tef0:1192};
for(const alpha of [0,15])for(const beta of [0,30])for(const Ft of [-50,0,50])for(let j=0;j<=20;j++){
 const pp={...p,alpha,beta,loadMode:'nt',Fn:300,Ft},t=p.te+(p.tc-p.te)*j/20,s=stat.solve(pp,t);
 assert(s.valid,s.reason);assert.equal(Object.keys(s.bodies).length,6);near(s.maxForce,0,1e-6);near(s.maxMoment,0,1e-6);near(s.virtualWorkError,0,1e-6);checks++;
 for(const b of [s.ab,s.cd,s.ef])near(b.U-b.L,b.delta);
 const noPreload=stat.solve({...pp,Tab0:0,Tcd0:0,Tef0:0},t);near(s.tau2,noPreload.tau2);near(s.tau4,noPreload.tau4);
}
const solver=t=>stat.solve(p,t),r=peaks.calculate(solver,p);assert.equal(r.invalid,0);
for(const [key,peak] of Object.entries(r.forces)){
 const [i,name]=key.split(':'),s=solver(peak.theta),f=s.bodies[i].forces.flatMap(f=>[f,...(f.components??[])]).concat(s.bodies[i].references??[]).find(f=>f.name===name),v=+i===6?kin.global(p,f.vec):f.vec;
 near(stat.norm(v),peak.magnitude);near(v[0],peak.vector[0]);near(v[1],peak.vector[1]);
}
for(let j=0;j<=1440;j++){
 const t=p.te+(p.tc-p.te)*j/1440,s=solver(t);for(const [i,b] of Object.entries(s.bodies))for(const f of b.forces){const peak=r.forces[i+':'+f.name];assert(stat.norm(f.vec)<=peak.magnitude+1e-4,JSON.stringify({key:i+":"+f.name,t,actual:stat.norm(f.vec),peak}));checks++;}
}
vm.runInContext(scripts[2],c);c.p=p;
const globalPeak=vm.runInContext('VSLPeaks.fixedAlpha(p,{beta:{min:p.beta,max:p.beta}})',c);assert(globalPeak.valid);
let maxSpan=0;for(let i=0;i<=1440;i++){const b=solver(p.te+(p.tc-p.te)*i/1440).ab;maxSpan=Math.max(maxSpan,b.U,b.L);}near(globalPeak.ab.value,maxSpan,.01);
const dependencies=process.argv[4]||root;
vm.runInContext(fs.readFileSync(path.join(dependencies,'fall-model.js'),'utf8')+'\n'+fs.readFileSync(path.join(dependencies,'fall-analysis.js'),'utf8'),c);
const analysis=vm.runInContext('VSLFallAnalysis.create()',c),trajectory=analysis.trajectory(p,.01);assert(trajectory.valid,trajectory.reason);
for(let j=0;j<=40;j++){const state=analysis.solve(p,.01,p.te+(p.tc-p.te)*j/40,true);assert(state.valid,state.reason);near(state.maxForce,0,1e-6);near(state.maxMoment,0,1e-6);near(state.virtualWorkError,0,1e-6);}
const fallPeaks=peaks.calculate(t=>analysis.solve(p,.01,t,true),p);assert.equal(fallPeaks.invalid,0);
console.log(JSON.stringify({checks,bodies:6,peakForces:Object.keys(r.forces).length,peakSolverEvaluations:r.evaluations,fallPeakForces:Object.keys(fallPeaks.forces).length,pretension:'shaft resultant',status:'passed'}));
