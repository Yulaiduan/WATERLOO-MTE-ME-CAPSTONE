/** Spring Lab 2 browser panel. Loaded by V7 after VSLApp and model.js.
 * Inputs are local calculator settings and the live sidebar/master angle; mm/deg/kg/N/Nm.
 * Outputs SVG diagrams/plots and DP snapshot state. No automatic workbook writes.
 * Uses the ideal static 2:1 tackle only; physical spring dimensions are not inferred.
 */
(()=>{
 'use strict';
 const M=VSLSpringLab2Model,app=window.VSLApp,$=id=>document.getElementById(id);
 const fmt=(x,d=2)=>Number.isFinite(x)?(Math.abs(x)<.5*10**-d?0:x).toFixed(d):'—';
 const esc=x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 let state=M.defaults(app.parameters),cache=null,lastKey='',invalid=false;
 const section=document.createElement('details');section.className='card sl2';section.id='springLab2';section.open=true;
 const field=(scope,key,label,unit,copy=false)=>`<div class="sl2-field"><label for="sl2-${scope}-${key}">${label}<small>${unit}</small></label><div class="sl2-input-pair">${key==='rate'?`<select id="sl2-${scope}-${key}" data-sl2-scope="${scope}" data-sl2-key="${key}">${M.rates.map(k=>`<option value="${k}">${k} lb/in</option>`).join('')}</select>`:`<input id="sl2-${scope}-${key}" data-sl2-scope="${scope}" data-sl2-key="${key}" type="number" step="any" ${['su'].includes(key)?'':'min="0"'}>`}${copy?`<button type="button" class="sl2-pull" data-sl2-pull="${key}" title="Copy ${label} from the simple case">Pull ↓</button>`:''}</div>${key==='rate'?`<small id="sl2-${scope}-metric-rate"></small>`:''}</div>`;
 const caseBlock=(scope,title,description)=>`<section class="sl2-case" aria-labelledby="sl2-${scope}-title"><header><div><h3 id="sl2-${scope}-title">${title}</h3><p>${description}</p></div></header><div class="sl2-controls">${field(scope,'rate','k · physical spring','FOX standard steel',scope==='complex')}${field(scope,'rh','r_h','mm · horn radius',scope==='complex')}${field(scope,scope==='simple'?'s':'sv',scope==='simple'?'s = S_v':'S_v','mm · pulley centre',scope==='complex')}${scope==='complex'?field(scope,'rs','r_s','mm · rope-centreline radius')+field(scope,'su','S_u','mm · signed pulley offset')+`<div class="sl2-field sl2-route"><label for="sl2-complex-route">Cable routing<small>Incoming tangent / outgoing side</small></label><select id="sl2-complex-route"><option value="cw">Right / clockwise</option><option value="ccw">Left / counterclockwise</option></select></div><div class="sl2-field sl2-mode"><label for="sl2-complex-preloadMode">Preload<small>Physical spring force at 90°</small></label><select id="sl2-complex-preloadMode"><option value="ideal">Keep ideal preload</option><option value="fit">Refit to sidebar mass</option></select><button type="button" id="sl2-preload-reset" class="sl2-preload-reset" title="Clear the manual override and apply the selected calculated preload">Reset preload</button></div><label class="sl2-lock"><input id="sl2-complex-linkSu" type="checkbox"> |S_u| = r_s · sign follows routing</label>`:''}</div><div id="sl2-${scope}-status" class="sl2-status" role="status"></div><div id="sl2-${scope}-mass" class="sl2-mass"></div><div id="sl2-${scope}-metrics" class="sl2-table-wrap"></div><div class="sl2-visuals"><div class="sl2-schematic"><div class="sl2-schematic-head"><strong>Live geometry</strong><span id="sl2-${scope}-clearance"></span></div><svg id="sl2-${scope}-diagram" viewBox="0 0 500 360" role="img" aria-label="${title} horn, rope and pulley schematic"></svg><div id="sl2-${scope}-live" class="sl2-live"></div></div><div class="sl2-chart-wrap"><div class="sl2-chart-head"><strong>Total compression &amp; force</strong><span>Spring (rope)</span></div><svg id="sl2-${scope}-curve" viewBox="0 0 1000 350" role="img" aria-label="${title} total spring and rope displacement and force versus lambda2"></svg><div id="sl2-${scope}-hover" class="sl2-hover">Drag the master θ₂ slider to follow the pose.</div></div></div>${scope==='complex'?`<div class="sl2-residual-head"><strong>Residual hip-motor torque · τ₂</strong><span id="sl2-peak"></span></div><div class="sl2-torque-wrap"><svg id="sl2-torque" viewBox="0 0 1000 280" role="img" aria-label="Signed residual hip motor torque versus lambda2"></svg></div>`:''}</section>`;
 section.innerHTML=`<summary><span>Spring Lab 2</span><small>Choose a spring rate → predict chassis mass → test pulley effects</small></summary><div class="sl2-body"><div class="sl2-intro"><span class="sl2-badge">2:1 block &amp; tackle</span><span>Spring travel = rope payout ÷ 2 · Spring force = 2 × rope tension</span></div><div class="sl2-master"><span id="sl2-master-range"></span><button id="sl2-master-180" type="button">Set master θ₂c to 180°</button></div>${caseBlock('simple','Simple case · ideal point S','r_s = 0, S_u = 0. Predict the chassis mass from k, r_h and s, with all vehicle mass at the chassis.')}${caseBlock('complex','Complex case · finite pulley','Test the sidebar masses with tangent cable length and pulley wrap. Choose routing and optionally refit only the preload.')}<details class="sl2-definitions"><summary>Definitions, assumptions &amp; spring-rate source</summary><p>λ₂ = θ₂ − 90°. All l values are total compression / equivalent rope draw-in, including preload; they are not the physical free or compressed spring lengths. p₀ and l₀ refer to θ₂ = 90° (λ₂ = 0°). l_c and p_c use the master θ₂c. Δl is max minus min over the normal master θ₂e–θ₂c range.</p><p>In the ideal case with s &gt; r_h: rope l₀ = s − r_h; spring l₀ = (s − r_h)/2. Full-wrap rope l_max = l₀ + 2r_h; spring l_max = l₀ + r_h. Full-wrap outputs are geometric envelopes only and do not qualify inversion or a physical FOX part.</p><p>Ideal chassis mass per leg = k r_h s / [4 g (L₂ + L₃)]. This assumes q_ab = 2, α = φ₀ = 0 and massless legs. The complex case uses the actual sidebar kinematics and active component masses under static 1G support (no impact or prescribed lateral force). The fixed preload is copied from the simple case as a force; edit the complex Spring p₀ cell to override it, and use Reset preload to reapply the selected calculator; “Refit” minimizes sampled peak |τ₂| over normal travel while retaining nonnegative compression from 90° through θ₂c.</p><p>r_s is the cable centreline radius. d_clear = hypot(S_u, S_v) − r_h − r_s is the shortest gap between circles, independent of the current horn pose. Enable “Sync with Spring Lab 2” in the sidebar to drive the ideal spring and the rest of V7 from this complex case. Otherwise the calculators stay independent.</p><p><a href="${M.source}" target="_blank" rel="noopener">FOX standard steel spring specifications</a> · Common rates 250–700 lb/in in 50 lb/in steps; additional listed standard-steel rates are also available here. Selecting a rate does not establish a particular part’s travel rating.</p></details><p class="sl2-save-note">Save these inputs with the DP row’s <strong>Save</strong> button, then <strong>Save Excel</strong> to write the library. Loading a DP restores both calculators.</p></div>`;
 const anchor=$('masterRibbonStart')||$('masterControls').closest('section');anchor.after(section);
 function sync(){
  for(const scope of ['simple','complex'])for(const key of scope==='simple'?['rate','rh','s']:['rate','rh','sv','rs','su']){const el=$(`sl2-${scope}-${key}`);if(document.activeElement!==el||(scope==='complex'&&key==='su'&&state.complex.linkSu))el.value=state[scope][key];}
  $('sl2-complex-route').value=state.complex.route;$('sl2-complex-preloadMode').value=state.complex.preloadMode;$('sl2-complex-linkSu').checked=state.complex.linkSu;
  $('sl2-complex-su').readOnly=state.complex.linkSu;
  for(const scope of ['simple','complex'])$(`sl2-${scope}-metric-rate`).textContent=fmt(state[scope].rate*M.LB_IN,3)+' N/mm';
 }
 const headings=[['p₀','N · at 90°','p0'],['l₀','mm · at 90°','l0'],['p_c','N · at θ₂c','pc'],['l_c','mm · at θ₂c','lc'],['Δl','mm · normal travel','delta'],['p_full','N · full-wrap max','pFull'],['l_max','mm · full-wrap max','lMax']];
 function table(result){return `<table><thead><tr><th>Perspective</th>${headings.map(([title,unit])=>`<th>${title}<small>${unit}</small></th>`).join('')}</tr></thead><tbody>${['Spring','Rope'].map((name,i)=>`<tr><th>${name}</th>${headings.map(([,unit,key])=>`<td>${result.kind==='complex'&&i===0&&key==='p0'?`<input id="sl2-complex-p0" class="sl2-preload-input" type="number" min="0" step="any" value="${fmt(result.metrics.p0)}" data-preload-reference="${fmt(result.metrics.p0)}" aria-label="Complex spring preload p0 N" title="Edit physical spring preload in N; Enter or leave the field to apply. Reset preload restores the selected calculator.">`:fmt(result.metrics[key]===null?null:result.metrics[key]*(i?(unit.startsWith('N')?.5:2):1))}</td>`).join('')}</tr>`).join('')}</tbody></table>`;}
 function mass(result){return `<div><span>${result.kind==='simple'?'Theoretical chassis mass':'Sidebar chassis + payload'}</span><table><tbody><tr><th>Total vehicle chassis</th><td>${fmt(result.totalChassisMass)} kg</td></tr><tr><th>Per leg · ÷4</th><td>${fmt(result.massPerLeg)} kg</td></tr></tbody></table></div>${result.kind==='complex'?`<div class="sl2-torque-headline"><span>Residual torque · normal range</span><table><tbody><tr><th>Min τ₂</th><td id="sl2-torque-min">${result.minTorque>0?'+':''}${fmt(result.minTorque,3)} Nm</td></tr><tr><th>Max τ₂</th><td id="sl2-torque-max">${result.maxTorque>0?'+':''}${fmt(result.maxTorque,3)} Nm</td></tr></tbody></table></div>`:''}<p>${result.kind==='simple'?'Massless legs · q_ab = 2 · α = φ₀ = 0 · L₂ + L₃ from sidebar.':`Active leg components add ${fmt(result.totalVehicleMass-result.totalChassisMass)} kg total. All-in vehicle mass: ${fmt(result.totalVehicleMass)} kg.`}</p>`;}
 function graph(result,torque=false){
  const rows=result.rows,W=1000,H=torque?280:350,L=125,RR=torque?35:155,T=38,B=65,p=app.parameters,lo=90,hi=p.tc;
  const xs=t=>L+(t-lo)/(hi-lo)*(W-L-RR);
  let values=rows.map(z=>torque?z.tau:z.x),min=torque?Math.min(0,...values):Math.min(0,...values),max=Math.max(0,...values),pad=Math.max(1e-8,max-min)*.12;
  min=torque?min-pad:(min<0?min-pad:0);max+=pad;if(max-min<1e-7){min=-1;max=1;}
  const y=v=>H-B-(v-min)/(max-min)*(H-T-B),forceMax=Math.max(1,...rows.map(z=>z.force))*1.25,yf=f=>H-B-f/forceMax*(H-T-B);
  let svg=`<rect x="${L}" y="${T}" width="${Math.max(0,xs(p.te)-L)}" height="${H-T-B}" fill="#f3f5f7"/><text x="${L}" y="18" fill="${torque?'#8a5cd6':'#087f82'}">${torque?'Signed τ₂ · Nm':'Compression · mm (rope mm)'}</text>${torque?'':`<text x="${W-RR}" y="18" text-anchor="end" fill="#bd691f">Force · N (rope N)</text>`}`;
  for(let i=0;i<=4;i++){
   const v=min+(max-min)*i/4,yy=y(v);svg+=`<line x1="${L}" x2="${W-RR}" y1="${yy}" y2="${yy}" stroke="#e1e8ec"/><text x="${L-10}" y="${yy+4}" text-anchor="end">${torque?fmt(v):fmt(v,1)+' ('+fmt(2*v,1)+')'}</text>`;
   if(!torque){const f=forceMax*i/4;svg+=`<text x="${W-RR+10}" y="${yf(f)+4}">${fmt(f,0)} (${fmt(f/2,0)})</text>`;}
  }
  for(let i=0;i<=4;i++){const theta=lo+(hi-lo)*i/4,xx=xs(theta);svg+=`<text x="${xx}" y="${H-B+20}" text-anchor="middle">${fmt(theta-90,1)}°</text><text x="${xx}" y="${H-B+37}" text-anchor="middle" fill="#75828b">(${fmt(theta,1)}°)</text>`;}
  const path=(key,fy)=>rows.map((z,i)=>(i?'L':'M')+xs(z.theta).toFixed(3)+','+fy(z[key]).toFixed(3)).join(' ');
  svg+=`<path d="${path(torque?'tau':'x',y)}" fill="none" stroke="${torque?'#8a5cd6':'#087f82'}" stroke-width="2.8"/>`;
  if(!torque)svg+=`<path d="${path('force',yf)}" fill="none" stroke="#bd691f" stroke-dasharray="7 4" stroke-width="2.3"/>`;
  if(torque)svg+=`<line x1="${L}" x2="${W-RR}" y1="${y(0)}" y2="${y(0)}" stroke="#a3aeb5" stroke-dasharray="4 4"/>`;
  const scope=torque?'torque':result.kind;
  svg+=`<line id="sl2-${scope}-cursor" x1="${xs(app.theta2)}" x2="${xs(app.theta2)}" y1="${T}" y2="${H-B}" stroke="#233e50" stroke-width="1.3" stroke-dasharray="3 3"/><text x="${(L+W-RR)/2}" y="${H-5}" text-anchor="middle">λ₂ (θ₂) · degrees</text>`;
  const el=$(torque?'sl2-torque':`sl2-${result.kind}-curve`);el.innerHTML=svg;el.dataset.left=L;el.dataset.right=RR;
  if(!torque)el.onpointermove=e=>{const rect=el.getBoundingClientRect(),px=(e.clientX-rect.left)/rect.width*W,theta=Math.max(lo,Math.min(hi,lo+(px-L)/(W-L-RR)*(hi-lo))),x=result.xAt(theta),force=result.k*Math.max(0,x);$(`sl2-${result.kind}-hover`).textContent=`λ₂ ${fmt(theta-90,1)}° (θ₂ ${fmt(theta,1)}°) · Compression ${fmt(x)} (${fmt(2*x)}) mm · Force ${fmt(force)} (${fmt(force/2)}) N`;};
 }
 function schematic(result,theta){
  const p=result.geometry,r=p.hornR,s=[p.Su,p.Sv],h=[r*Math.cos(theta*Math.PI/180),r*Math.sin(theta*Math.PI/180)];
  let z=null,route=null;if(result.kind==='complex'){z=VSLSpring.geometry(p,theta);route=VSLSpring.exit(p);if(!z.valid){$(`sl2-${result.kind}-diagram`).innerHTML=`<text x="15" y="30">${esc(z.reason)}</text>`;return;}}
  const sign=result.kind==='complex'&&result.settings.route==='ccw'?-1:1,out=route?.out??s,end=route?[out[0]+route.direction[0]*r*1.5,out[1]+route.direction[1]*r*1.5]:[s[0]+r*1.4,s[1]];
  const lowX=Math.min(-r,s[0]-p.rs,end[0]),highX=Math.max(r,s[0]+p.rs,end[0]),lowY=Math.min(-r,s[1]-p.rs,end[1]),highY=Math.max(r,s[1]+p.rs,end[1]);
  const scale=Math.min(390/(highX-lowX),250/(highY-lowY)),ox=55-lowX*scale,oy=40+highY*scale;
  const pt=v=>[ox+v[0]*scale,oy-v[1]*scale],P=v=>pt(v).join(','),circle=(center,radius,attrs)=>`<circle cx="${pt(center)[0]}" cy="${pt(center)[1]}" r="${radius*scale}" ${attrs}/>`;
  const line=(a,b,attrs)=>`<line x1="${pt(a)[0]}" y1="${pt(a)[1]}" x2="${pt(b)[0]}" y2="${pt(b)[1]}" ${attrs}/>`;
  const text=(v,label,attrs='')=>`<text x="${pt(v)[0]}" y="${pt(v)[1]}" ${attrs}>${label}</text>`;
  let svg=`<defs><marker id="sl2-${result.kind}-arrow" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10Z" fill="#b16a16"/></marker></defs>`;
  svg+=line([0,0],[0,Math.max(r,s[1])+r*.15],'stroke="#c5ced4" stroke-dasharray="3 4"')+line([0,0],[r*1.15,0],'stroke="#c5ced4" stroke-dasharray="3 4"');
  svg+=circle([0,0],r,'fill="none" stroke="#8ca1b0" stroke-width="1.5" stroke-dasharray="5 4"');
  const arc=Array.from({length:31},(_,i)=>{const a=(90+(theta-90)*i/30)*Math.PI/180;return P([.3*r*Math.cos(a),.3*r*Math.sin(a)]);});
  svg+=`<polyline points="${arc.join(' ')}" fill="none" stroke="#8a5cd6" stroke-width="1.5"/>`;
  const labelAngle=(90+(theta-90)*.5)*Math.PI/180;svg+=text([.42*r*Math.cos(labelAngle),.42*r*Math.sin(labelAngle)],'λ₂','fill="#8a5cd6"');
  if(result.kind==='simple')svg+=line([0,0],s,'stroke="#9ab6bd" stroke-width="1" stroke-dasharray="3 4"')+text([r*.12,s[1]*.65],'s = S_v','fill="#087f82"');
  if(p.rs>0)svg+=line(s,[s[0]+p.rs,s[1]],'stroke="#087f82" stroke-width="1"')+text([s[0]+p.rs,s[1]],'r_s','dx="6" dy="13" fill="#087f82"');

  if(p.rs>0)svg+=circle(s,p.rs,'fill="#e8f3f3" stroke="#087f82" stroke-width="2"');else svg+=circle(s,2/scale,'fill="#087f82"');
  svg+=line([0,0],h,'stroke="#315d88" stroke-width="5" stroke-linecap="round"')+line(h,z?.Q??s,'stroke="#c57225" stroke-width="2.5"');
  if(z&&p.rs>0){const sense=result.settings.route==='ccw'?1:-1,arc=Array.from({length:81},(_,i)=>{const a=z.psi+sense*z.wrap*i/80;return P([s[0]+p.rs*Math.cos(a),s[1]+p.rs*Math.sin(a)]);});svg+=`<polyline points="${arc.join(' ')}" fill="none" stroke="#c57225" stroke-width="3"/>`;}
  svg+=line(out,end,'stroke="#c57225" stroke-width="2.5"');
  if(p.rs>0){const d=Math.hypot(...s),unit=s.map(v=>v/d),a=unit.map(v=>v*r),b=s.map((v,i)=>v-p.rs*unit[i]);svg+=line(a,b,`stroke="#b16a16" stroke-width="2" marker-start="url(#sl2-${result.kind}-arrow)" marker-end="url(#sl2-${result.kind}-arrow)"`);const mid=a.map((v,i)=>(v+b[i])/2);svg+=text(mid,'d_clear','dx="10" dy="2" fill="#925715"');}
  svg+=circle([0,0],3/scale,'fill="#233e50"')+circle(h,3.5/scale,'fill="#315d88"')+circle(s,2.5/scale,'fill="#087f82"');
  svg+=text([0,0],'O','dx="-15" dy="16"')+text(h,'H','dx="8" dy="-8"')+text(s,'S','dx="10" dy="-8"')+text(h.map(v=>v*.48),'r_h','dx="10" dy="-3"');
  svg+=`<text x="18" y="325" fill="#596f7d">S = (${fmt(s[0],1)}, ${fmt(s[1],1)}) mm · ${p.rs?`r_s = ${fmt(p.rs,1)} mm`:'point guide'}</text><text x="18" y="346" fill="#a55f1e">${sign>0?'→':'←'} Rope to 2:1 moving block · F_s = 2T · x_s = x_rope / 2</text>`;
  $(`sl2-${result.kind}-diagram`).innerHTML=svg;
  const x=result.xAt(theta),force=result.k*Math.max(0,x);$(`sl2-${result.kind}-live`).textContent=`λ₂ ${fmt(theta-90,1)}° (θ₂ ${fmt(theta,1)}°) · Spring ${fmt(x)} mm / ${fmt(force)} N · Rope ${fmt(2*x)} mm / ${fmt(force/2)} N`;
 }
 function failure(scope,error){$(`sl2-${scope}-status`).textContent=error.message;$(`sl2-${scope}-status`).className='sl2-status error';for(const name of ['mass','metrics','diagram','curve','live','clearance'])$(`sl2-${scope}-${name}`).innerHTML='';if(scope==='complex'){$('sl2-torque').innerHTML='';$('sl2-peak').textContent='';}}
 function render(){
  const p=app.parameters,key=JSON.stringify([state,...['L2','L3','ra','rb','alpha','phi0','g','te','tc','m1','m2','m3','m5','m6'].map(k=>p[k])]);
  if(key===lastKey&&cache)return;lastKey=key;cache={};invalid=false;
  $('sl2-master-range').textContent=`Normal travel: θ₂ ${fmt(p.te,1)}–${fmt(p.tc,1)}° · λ₂ ${fmt(p.te-90,1)}–${fmt(p.tc-90,1)}° · All displacements include preload.`;
  $('sl2-master-180').disabled=p.tc===180||p.te>=180;
  sync();
  try{
   cache.simple=M.simple(state.simple,p);const r=cache.simple;$('sl2-simple-mass').innerHTML=mass(r);$('sl2-simple-metrics').innerHTML=table(r);
   const idealMismatch=Math.abs(p.ra/p.rb-2)>1e-9||Math.abs(p.alpha)>1e-9||Math.abs(p.phi0)>1e-9;
   $('sl2-simple-status').textContent=idealMismatch?'Ideal mass assumes q_ab = 2 and α = φ₀ = 0. The complex case uses the actual sidebar values.':'Exact ideal compensation · matched zero-length force intercept · fixed 2:1 reduction.';
   $('sl2-simple-status').className='sl2-status'+(idealMismatch?' warning':'');graph(r);
  }catch(e){invalid=true;failure('simple',e);}
  try{
   if(!cache.simple)throw Error('Correct the simple-case inputs to define the reference preload.');
   cache.complex=M.complex(state.complex,p,cache.simple,VSLSpring);const r=cache.complex;$('sl2-complex-mass').innerHTML=mass(r);$('sl2-complex-metrics').innerHTML=table(r);
   $('sl2-complex-clearance').textContent='d_clear = '+fmt(r.gap)+' mm';
   const note=state.complex.manualPreload!=null?`Manual spring p₀ = ${fmt(r.p0)} N. Reset preload restores the selected calculator.`:state.complex.preloadMode==='ideal'?`Using simple-case p₀ = ${fmt(cache.simple.metrics.p0)} N.`:'Preload refitted to sidebar mass over the normal master range.';
   $('sl2-complex-status').textContent=note+(r.slack?' Cable loses tension within the reference/working range.':r.gap<15?' Circle clearance is below the previous 15 mm design target.':'')+(r.fullReason?' Full-wrap result unavailable: '+r.fullReason:'');
   $('sl2-complex-status').className='sl2-status'+(r.slack||r.gap<15||r.fullReason?' warning':'');
   $('sl2-peak').textContent=`Normal range: peak |τ₂| ${fmt(r.peakTorque,3)} Nm · RMS ${fmt(r.rmsTorque,3)} Nm`;graph(r);graph(r,true);
  }catch(e){invalid=true;failure('complex',e);}
  window.dispatchEvent(new CustomEvent('vsl-spring-lab2-update',{detail:cache.complex??null}));
  live();
 }
 function live(){
  if(!cache)return;const theta=app.theta2,p=app.parameters;
  for(const scope of ['simple','complex'])if(cache[scope]){schematic(cache[scope],theta);const el=$(`sl2-${scope}-cursor`);if(el){const x=125+(theta-90)/(p.tc-90)*(1000-125-155);el.setAttribute('x1',x);el.setAttribute('x2',x);}}
  const cursor=$('sl2-torque-cursor');if(cursor){const x=125+(theta-90)/(p.tc-90)*(1000-125-35);cursor.setAttribute('x1',x);cursor.setAttribute('x2',x);}
 }
 function changed(){if(state.complex.linkSu)state.complex.su=(state.complex.route==='ccw'?-1:1)*state.complex.rs;lastKey='';render();}
 section.querySelectorAll('[data-sl2-key]').forEach(el=>el.addEventListener('input',()=>{state[el.dataset.sl2Scope][el.dataset.sl2Key]=el.valueAsNumber??Number(el.value);if(el.tagName==='SELECT')state[el.dataset.sl2Scope][el.dataset.sl2Key]=Number(el.value);changed();}));
 for(const key of ['route','preloadMode'])$('sl2-complex-'+key).onchange=()=>{state.complex[key]=$('sl2-complex-'+key).value;if(key==='preloadMode')state.complex.manualPreload=null;changed();};
 $('sl2-complex-linkSu').onchange=()=>{state.complex.linkSu=$('sl2-complex-linkSu').checked;changed();};
 section.querySelectorAll('[data-sl2-pull]').forEach(el=>el.onclick=()=>{const key=el.dataset.sl2Pull;state.complex[key]=state.simple[key==='sv'?'s':key];changed();});
 function commitPreload(el){
  const value=el.valueAsNumber;
  if(!Number.isFinite(value)||value<0){el.setAttribute('aria-invalid','true');$('sl2-complex-status').textContent='Enter a finite nonnegative spring preload in N.';$('sl2-complex-status').className='sl2-status error';invalid=true;return false;}
  state.complex.manualPreload=value;changed();return true;
 }
 section.addEventListener('change',event=>{if(event.target.id==='sl2-complex-p0')commitPreload(event.target);});
 section.addEventListener('keydown',event=>{if(event.target.id==='sl2-complex-p0'&&event.key==='Enter'){event.preventDefault();event.target.blur();}});
 $('sl2-preload-reset').onclick=()=>{state.complex.manualPreload=null;changed();};
 $('sl2-master-180').onclick=()=>{app.applyLabContext({...app.parameters,tc:180});render();};
 window.VSLSpringLab2={capture(){const edit=$('sl2-complex-p0');if(edit&&edit.value!==edit.dataset.preloadReference&&!commitPreload(edit))throw Error('Correct the manual spring preload before saving the DP.');if(invalid)throw Error('Correct Spring Lab 2 inputs before saving the DP.');return {...M.normalize(state,app.parameters),view:{open:section.open}};},apply(raw){state=M.normalize(raw,app.parameters);section.open=raw?.view?.open??true;lastKey='';render();},updateLive(){render();live();},get settings(){return JSON.parse(JSON.stringify(state));},get results(){return cache;}};
 if(window.VSLSpringLab2Pending!==undefined)window.VSLSpringLab2.apply(window.VSLSpringLab2Pending);else render();
 setInterval(()=>{if(section.open)window.VSLSpringLab2.updateLive();},200);
})();
