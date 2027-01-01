/** Spring Lab 2: fixed-rate 2:1 tackle, ideal mass inversion and finite-pulley comparison.
 * Browser/Node module. Inputs mm, N/mm (UI lb/in), kg, degrees; outputs mm/N/kg/Nm.
 * Call simple(settings,system) or complex(settings,system,simpleResult,VSLSpring).
 * No writes. Ideal frictionless parallel tackle; no buckling, fatigue or part qualification.
 */
const VSLSpringLab2Model=(()=>{
 'use strict';
 const R=Math.PI/180,N=2,LB_IN=4.4482216152605/25.4;
 const rates=[150,200,225,250,275,300,325,350,400,450,500,550,600,650,700,800];
 const source='https://tech.ridefox.com/bike/general-info/918/spring-calculator--all-rear-shock-spring-information';
 const clone=x=>JSON.parse(JSON.stringify(x));
 function defaults(p){
  const rh=Number.isFinite(p.hornR)&&p.hornR>0?p.hornR:60;
  const sv=Math.max(Number.isFinite(p.Sv)?p.Sv:120,rh+20);
  return {schema:'vsl-spring-lab2/v1',simple:{rate:300,rh,s:sv},complex:{rate:300,rh,rs:20,sv,su:20,linkSu:true,route:'cw',preloadMode:'ideal',manualPreload:null}};
 }
 function normalize(raw,p){
  const base=defaults(p);if(raw==null)return base;
  if(raw.schema!=='vsl-spring-lab2/v1')throw Error('Unsupported Spring Lab 2 settings.');
  const out={schema:base.schema,simple:{...base.simple,...raw.simple},complex:{...base.complex,...raw.complex}};
  validate(out.simple,false);validate(out.complex,true);
  if(out.complex.linkSu)out.complex.su=(out.complex.route==='ccw'?-1:1)*out.complex.rs;
  return out;
 }
 function validate(v,complex){
  if(!rates.includes(v.rate))throw Error('Choose a FOX standard steel spring rate.');
  if(!Number.isFinite(v.rh)||v.rh<=0)throw Error('r_h must be positive.');
  if(!complex){if(!Number.isFinite(v.s)||v.s<=v.rh)throw Error('Simple case requires s > r_h.');return;}
  if(!['rs','sv','su'].every(k=>Number.isFinite(v[k]))||v.rs<0||v.sv<=0)throw Error('Use finite geometry, r_s ≥ 0 and S_v > 0.');
  if(v.manualPreload!=null&&(!Number.isFinite(v.manualPreload)||v.manualPreload<0))throw Error('Manual spring preload must be a finite nonnegative force in N.');
  if(!['cw','ccw'].includes(v.route)||!['ideal','fit'].includes(v.preloadMode)||typeof v.linkSu!=='boolean')throw Error('Invalid routing or preload mode.');
 }
 function systemCheck(p){
  if(!['L2','L3','g','te','tc'].every(k=>Number.isFinite(p[k]))||p.L2<=0||p.L3<=0||p.g<=0)throw Error('The sidebar needs positive link lengths and gravity.');
  if(p.te<90||p.tc<=p.te||p.tc>270)throw Error('Use master bounds 90° ≤ θ₂e < θ₂c ≤ 270°.');
 }
 const angles=(lo,hi,count=721)=>Array.from({length:count},(_,i)=>lo+(hi-lo)*i/(count-1));
 function point(theta,x,k,extra={}){return {theta,lambda:theta-90,x,ropeX:N*x,force:k*Math.max(0,x),tension:k*Math.max(0,x)/N,...extra};}
 function metrics(k,x0,xc,work,full){
  return {p0:k*x0,l0:x0,pc:k*Math.max(0,xc),lc:xc,delta:work.max-work.min,
   workMin:work.min,workMax:work.max,pFull:full? k*Math.max(0,full.max):null,lMax:full?.max??null,fullTheta:full?.theta??null};
 }
 function simple(v,p){
  validate(v,false);systemCheck(p);
  const k=v.rate*LB_IN,c=t=>Math.sqrt((v.s-v.rh)**2+2*v.s*v.rh*(1-Math.sin(t*R))),x=t=>c(t)/N;
  const x0=x(90),theta=angles(90,p.tc),rows=theta.map(t=>point(t,x(t),k));
  const work=angles(p.te,p.tc).map(x),full={max:(v.s+v.rh)/N,theta:270};
  const massPerLeg=k*v.rh*v.s/(N*N*p.g*(p.L2+p.L3));
  return {kind:'simple',k,settings:clone(v),rows,xAt:x,massPerLeg,totalChassisMass:4*massPerLeg,
   geometry:{hornR:v.rh,Su:0,Sv:v.s,rs:0,nu:0},
   metrics:metrics(k,x0,x(p.tc),{min:Math.min(...work),max:Math.max(...work)},full),
   assumptions:'Massless legs; q_ab = 2, α = φ₀ = 0; spring compression = virtual rope length / 2.'};
 }
 function gravity(p,t){
  const q=p.ra/p.rb,b=(p.phi0+(180-t)*(q-1))*R,a=p.alpha*R;
  const du=p.L2*Math.sin(t*R)+p.L3*(1-q)*Math.sin(b),dv=-p.L2*Math.cos(t*R)-p.L3*(1-q)*Math.cos(b);
  const J=-Math.sin(a)*du+Math.cos(a)*dv,JB=-Math.sin(a)*p.L2*Math.sin(t*R)-Math.cos(a)*p.L2*Math.cos(t*R);
  const total=p.m1+p.m2+p.m3+p.m5+p.m6;
  return p.g*((total-p.m6-.5*p.m3)*J-(.5*(p.m2+p.m3)+p.m5)*JB)/1000;
 }
 // Exact minimax preload on the selected pose grid: intersect affine |a*p0+b| ≤ E.
 function fitPreload(rows,k,lower){
  const terms=rows.map(z=>({a:z.derivative/(1000*N),b:k*z.delta*z.derivative/(1000*N)-z.gravity}));
  const bounds=error=>{let lo=lower,hi=Infinity;for(const {a,b} of terms){
   if(Math.abs(a)<1e-14){if(Math.abs(b)>error+1e-10)return null;continue;}
   let u=(-error-b)/a,v=(error-b)/a;if(u>v)[u,v]=[v,u];lo=Math.max(lo,u);hi=Math.min(hi,v);if(lo>hi+1e-10)return null;
  }return [lo,hi];};
  let lo=0,hi=Math.max(...terms.map(z=>Math.abs(z.a*lower+z.b)));
  for(let i=0;i<65;i++){const mid=(lo+hi)/2;if(bounds(mid))hi=mid;else lo=mid;}
  const feasible=bounds(hi+1e-8);if(!feasible)throw Error('No finite preload fit found.');
  return Number.isFinite(feasible[1])?(feasible[0]+feasible[1])/2:feasible[0];
 }
 function complex(v,p,ideal,geo){
  validate(v,true);systemCheck(p);
  if(!['m1','m2','m3','m5','m6','alpha','phi0','ra','rb'].every(k=>Number.isFinite(p[k]))||p.ra<=0||p.rb<=0)throw Error('Sidebar mass/kinematic inputs are incomplete.');
  const k=v.rate*LB_IN,su=v.linkSu?(v.route==='ccw'?-1:1)*v.rs:v.su;
  const pp={...p,hornR:v.rh,rs:v.rs,Su:su,Sv:v.sv,nu:0,pulleyWrap:v.route,te:90};
  const gap=Math.hypot(su,v.sv)-v.rh-v.rs;
  if(gap<=0)throw Error('Horn and pulley circles touch or overlap. Increase S_v / |S_u| or reduce a radius.');
  const ref=geo.geometry(pp,90);if(!ref.valid)throw Error(ref.reason);
  const shape=geo.interval(pp,p.te,p.tc),whole=geo.interval(pp,90,p.tc);if(!shape.valid||!whole.valid)throw Error(shape.reason||whole.reason);
  const row=t=>{const z=geo.geometry(pp,t);if(!z.valid)throw Error(z.reason);return {theta:t,delta:(z.payout-ref.payout)/N,derivative:z.derivative,gravity:gravity(p,t)};};
  const workTs=[...new Set([...angles(p.te,p.tc),...geo.candidates(pp,p.te,p.tc)])].sort((a,b)=>a-b);
  const working=workTs.map(row),lower=Math.max(0,-k*(whole.min-ref.payout)/N);
  const suggestedPreload=v.preloadMode==='fit'?fitPreload(working,k,lower):ideal.metrics.p0;
  const p0=v.manualPreload??suggestedPreload,x0=p0/k;
  const rows=[...new Set([...angles(90,p.tc),...geo.candidates(pp,90,p.tc)])].sort((a,b)=>a-b).map(t=>{
   const z=row(t),out=point(t,x0+z.delta,k,z);return {...out,tau:out.tension*z.derivative/1000-z.gravity};
  });
  const residual=working.map(z=>point(z.theta,x0+z.delta,k,{tau:k*Math.max(0,x0+z.delta)*z.derivative/(1000*N)-z.gravity}));
  const wide={...pp,te:-90,tc:270},fullShape=geo.interval(wide,-90,270);
  const fullRef=geo.geometry(wide,90),full=fullShape.valid&&fullRef.valid?{max:x0+(fullShape.max-fullRef.payout)/N,theta:fullShape.maxTheta}:null;
  const work={min:x0+(shape.min-ref.payout)/N,max:x0+(shape.max-ref.payout)/N};
  const totalChassisMass=4*p.m1,totalVehicleMass=4*(p.m1+p.m2+p.m3+p.m5+p.m6);
  return {kind:'complex',k,settings:{...v,su},geometry:pp,ref:ref.payout,rows,residual,totalChassisMass,totalVehicleMass,massPerLeg:p.m1,gap,p0,suggestedPreload,
   metrics:metrics(k,x0,x0+(geo.geometry(pp,p.tc).payout-ref.payout)/N,work,full),
   minTorque:Math.min(...residual.map(z=>z.tau)),maxTorque:Math.max(...residual.map(z=>z.tau)),
   peakTorque:Math.max(...residual.map(z=>Math.abs(z.tau))),rmsTorque:Math.sqrt(residual.reduce((a,z)=>a+z.tau*z.tau,0)/residual.length),
   fullReason:full?null:(fullShape.reason||fullRef.reason),slack:work.min<0||whole.min-ref.payout+N*x0<0,
   xAt:t=>x0+(geo.geometry(pp,t).payout-ref.payout)/N};
 }
 return {N,LB_IN,rates,source,defaults,normalize,validate,simple,complex,gravity,fitPreload,point};
})();
if(typeof module!=='undefined')module.exports=VSLSpringLab2Model;
