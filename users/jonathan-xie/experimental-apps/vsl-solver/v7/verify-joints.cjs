/** Joint decomposition and 1m fall/mount-torque parity. Run node verify-joints.cjs APP SNAPSHOT [DEPENDENCIES].
 * Inputs V7 sources and saved parameters mm/deg/kg/N/Nm; read-only numerical
 * checks. Radial joint resultants are not individual 3D bearing reactions.
 */
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict'),path=require('path');
const root=process.argv[2]||__dirname,dep=process.argv[4]||root,p=JSON.parse(fs.readFileSync(process.argv[3])).parameters;
const html=fs.readFileSync(path.join(root,'v7-springlab.html'),'utf8'),scripts=[...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/g)].filter(m=>!m[1].includes('src=')).map(m=>m[2]);scripts.forEach(s=>new vm.Script(s));
const c=vm.createContext({console});vm.runInContext(scripts.slice(0,2).join('\n')+'\n'+fs.readFileSync(path.join(dep,'fall-model.js'),'utf8')+'\n'+fs.readFileSync(path.join(root,'fall-analysis.js'),'utf8'),c);
const {stat,fall,analysis,peaks}=vm.runInContext('({stat:VSLStatic,fall:VSLFall,analysis:VSLFallAnalysis.create(),peaks:VSLFBDPeaks})',c);let checks=0;
const near=(a,b,t=1e-7)=>{assert(Math.abs(a-b)<t,`${a} != ${b}`);checks++;};
function verify(s){assert(s.valid,s.reason);near(s.maxForce,0,1e-6);near(s.maxMoment,0,1e-6);near(s.virtualWorkError,0,1e-6);
 for(const [name,joint] of Object.entries(s.jointLoads)){const sum=stat.add(...joint.components.map(x=>x.vec));near(sum[0],joint.vec[0]);near(sum[1],joint.vec[1]);}
 near(stat.norm(s.jointLoads.R_63.preload),p.Tef0);near(s.R63[0],s.Fw[0]);near(s.R63[1],s.Fw[1]);
 near(s.R23[0],-s.R32[0]);near(s.R36[1],-s.R63[1]);
 const tib=s.bodies[3].forces.find(f=>f.name==='R_63');assert(tib.components.some(f=>f.name==='F_63'));assert(tib.components.some(f=>f.label==='T_ef,0'));checks++;
}
for(let j=0;j<=100;j++)verify(stat.solve(p,p.te+(p.tc-p.te)*j/100));
const current=fall.withBelts(p,fall.solve(p,1,{samples:800}));assert(current.valid,current.reason);
let mountPeak=0,maxBeltDifference=0;
for(const row of current.rows){const s=analysis.solve(p,1,row.theta,true);verify(s);near(s.ab.delta,row.deltaTab,1e-6);const mount=s.bodies[1].couples[0].value;near(mount,-p.ra/p.rb*row.tauAB,1e-6);mountPeak=Math.max(mountPeak,Math.abs(mount));maxBeltDifference=Math.max(maxBeltDifference,Math.abs(s.ab.delta-row.deltaTab));}
near(mountPeak,p.ra/p.rb*current.peaks.tauAB,1e-6);
const result=peaks.calculate(t=>analysis.solve(p,1,t,true),p);assert.equal(result.invalid,0);assert(result.forces['3:F_63']);assert(result.forces['3:T_ef,0 [R_63]']);assert(result.forces['3:R_63']);
console.log(JSON.stringify({checks,fallHeightM:1,qab:p.ra/p.rb,peakMountNm:mountPeak,peakABNm:current.peaks.tauAB,maxBeltDifferenceN:maxBeltDifference,refinedPeakMountNm:result.couples['1:τ_mount,1'].magnitude,status:'passed'}));
