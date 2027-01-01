/** Read-only numerical checks for Spring Lab 2. Run node verify.cjs from this folder.
 * Reads the integrated V7 core and model.js; mm/N/kg/deg/Nm. Prints assertion count.
 * Checks energy, perfect compensation, exact tangent branches, refit and DP-state isolation.
 * No workbook writes and no measured/hardware qualification.
 */
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert/strict');
const root=path.resolve(__dirname,'../../vsl-solver/v7'),html=fs.readFileSync(path.join(root,'v7-springlab.html'),'utf8');
const core=[...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/g)].filter(m=>!m[1].includes('src=')).slice(0,2).map(m=>m[2]).join('\n');
const {geo,stat}=vm.runInNewContext(core+';({geo:VSLSpring,stat:VSLStatic});');
const M=require('./model.js');let checks=0;
const near=(a,b,tol=1e-8)=>{assert(Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<tol,`${a} != ${b}`);checks++;};
const good=(x,msg)=>{assert(x,msg);checks++;};
const base={...stat.defaults,L2:296.3,L3:296.3,ra:63.662,rb:31.831,te:120,tc:180,alpha:0,phi0:0,m1:13.5,m2:0,m3:0,m5:0,m6:0,g:9.81};
for(const rate of [250,300,650,700])for(const rh of [40,62,70])for(const s of [100,150]){
 const a={rate,rh,s},ideal=M.simple(a,base),k=rate*M.LB_IN;
 near(ideal.metrics.l0,(s-rh)/2);near(ideal.metrics.lMax,(s+rh)/2);near(ideal.metrics.lMax-ideal.metrics.l0,rh);
 near(ideal.totalChassisMass,4*ideal.massPerLeg);near(ideal.metrics.p0,k*ideal.metrics.l0);
 const p={...base,hornR:rh,Su:0,Sv:s,rs:0,nu:0,m1:ideal.massPerLeg};
 for(let theta=90;theta<=270;theta+=2.5){const z=geo.geometry(p,theta),x=ideal.xAt(theta),T=k*x/2;near(T*z.derivative/1000-M.gravity(p,theta),0);}
 // Independent spring-energy finite difference balances chassis potential gradient.
 for(const theta of [105,145,175]){const eps=1e-5,d=eps*180/Math.PI;
  const energy=t=>.5*k*ideal.xAt(t)**2/1000;
  near((energy(theta+d)-energy(theta-d))/(2*eps),M.gravity(p,theta),1e-6);
 }
 const finite=M.complex({rate,rh,sv:s,su:0,rs:0,linkSu:false,route:'cw',preloadMode:'ideal'},p,ideal,geo);
 near(finite.peakTorque,0);near(finite.metrics.lc,ideal.metrics.lc);near(finite.metrics.lMax,ideal.metrics.lMax);
}
for(const route of ['cw','ccw'])for(const mode of ['ideal','fit'])for(const rs of [0,10,20]){
 const p={...base,m1:34.4,m2:1.98,m3:.92,m5:.59,m6:0,alpha:15,tc:190};
 const ideal=M.simple({rate:300,rh:62,s:120},p),v={rate:650,rh:62,sv:120,su:route==='ccw'?-30:20,linkSu:false,rs,route,preloadMode:mode};
 const c=M.complex(v,p,ideal,geo);near(c.gap,Math.hypot(v.su,v.sv)-v.rh-rs);
 if(mode==='ideal')near(c.metrics.p0,ideal.metrics.p0);else good(!c.slack,'fitted preload maintains compression');
 const pp={...c.geometry,p0:c.metrics.p0/2,springK:c.k/4,springEnabled:true,loadMode:'yz',Fy:0,Fz:geo.totalMass(p)*p.g};
 for(const z of c.rows.filter((_,i)=>i%12===0)){
  const t=geo.state(pp,z.theta);near(t.force,z.tension);near(-t.tauS-M.gravity(p,z.theta),z.tau);
  const raw=stat.solve(pp,z.theta,false);good(raw.valid,raw.reason);near(raw.tau2,z.tau,1e-7);
  const eps=1e-5,dt=eps*180/Math.PI,fd=(geo.geometry(c.geometry,z.theta+dt).payout-geo.geometry(c.geometry,z.theta-dt).payout)/(2*eps);near(fd,geo.geometry(c.geometry,z.theta).derivative,1e-6);
 }
 if(mode==='fit')for(const dp of [-10,10]){const peak=Math.max(...c.residual.map(z=>Math.abs(c.k*Math.max(0,z.x+dp/c.k)*geo.geometry(c.geometry,z.theta).derivative/2000-M.gravity(p,z.theta))));good(peak>=c.peakTorque-1e-6,'minimax preload must beat nearby preloads');}
}
const p={...base},defaults=M.defaults(p),saved=JSON.parse(JSON.stringify(defaults));saved.complex.route='ccw';saved.complex.linkSu=false;saved.complex.su=-20;saved.complex.preloadMode='fit';
assert.deepEqual(M.normalize(saved,p),saved);checks++;
const copy=M.normalize(saved,p);copy.simple.rate=650;good(saved.simple.rate===300,'normalization must not alias a saved DP');
near(M.normalize(null,p).simple.rate,300);
for(const bad of [{rate:0,rh:60,s:120},{rate:300,rh:60,s:60}]){assert.throws(()=>M.simple(bad,p));checks++;}
assert.throws(()=>M.complex({...defaults.complex,rs:200},p,M.simple(defaults.simple,p),geo));checks++;
// Locked offset follows pulley radius; manual preload persists independently of either calculator.
for(const route of ['cw','ccw'])for(const rs of [10,20,25.4]){
 const direction=route==='ccw'?-1:1,settings={...defaults.complex,rh:62,sv:120,rs,route,linkSu:true};
 const normalized=M.normalize({...defaults,complex:settings},p);near(normalized.complex.su,direction*rs);
 const ideal=M.simple({rate:300,rh:62,s:120},p);
 for(const mode of ['ideal','fit'])for(const force of [0,1234.5,2200]){
  const manual=M.complex({...settings,preloadMode:mode,manualPreload:force},p,ideal,geo);
  near(manual.metrics.p0,force);near(manual.metrics.l0,force/manual.k);near(manual.geometry.Su,direction*rs);
  near(manual.minTorque,Math.min(...manual.residual.map(z=>z.tau)));near(manual.maxTorque,Math.max(...manual.residual.map(z=>z.tau)));
  near(manual.peakTorque,Math.max(Math.abs(manual.minTorque),Math.abs(manual.maxTorque)));
  const alternate=M.simple({rate:650,rh:62,s:120},p);
  near(M.complex({...settings,preloadMode:mode,manualPreload:force},p,alternate,geo).metrics.p0,force);
  const restored=M.complex({...settings,preloadMode:mode,manualPreload:null},p,ideal,geo);near(restored.metrics.p0,restored.suggestedPreload);
 }
}
const manualSaved={...defaults,complex:{...defaults.complex,manualPreload:1700.25}};
near(M.normalize(JSON.parse(JSON.stringify(manualSaved)),p).complex.manualPreload,1700.25);
for(const manualPreload of [-1,NaN,Infinity]){assert.throws(()=>M.complex({...defaults.complex,manualPreload},p,M.simple(defaults.simple,p),geo));checks++;}
for(const asset of ['ui.js','model.js'])new vm.Script(fs.readFileSync(path.join(__dirname,asset),'utf8'));
for(const source of [...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/g)].filter(m=>!m[1].includes('src=')))new vm.Script(source[2]);
good(html.includes('springLab2:window.VSLSpringLab2?.capture()'),'DP captures panel');
good((html.match(/window.VSLSpringLab2\?\.apply\(data.springLab2\)/g)||[]).length===2,'both config import paths restore panel');
console.log(JSON.stringify({status:'passed',checks,scope:'analytical model and browser contracts',hardwareValidated:false}));
