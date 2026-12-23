const $=id=>document.getElementById(id);
const fmt=(v,suffix='')=>v==null?'—':Number(v).toLocaleString(undefined,{maximumFractionDigits:2})+suffix;
const say=text=>{$('message').textContent=text};
async function api(path,options={}) {
  const r=await fetch(path,{...options,headers:{'Content-Type':'application/json',...options.headers}});
  if(!r.ok)throw new Error('HTTP '+r.status+' · '+(await r.text()).slice(0,180));
  return r.json();
}
const post=(url,data)=>api(url,{method:'POST',body:JSON.stringify(data)});
function canvas(id){
  const el=$(id),r=el.getBoundingClientRect(),d=window.devicePixelRatio||1;
  el.width=Math.max(1,r.width*d);el.height=Math.max(1,r.height*d);
  const c=el.getContext('2d');c.scale(d,d);return[c,r.width,r.height];
}
function graph(data){
  const [c,w,h]=canvas('graph');
  const pos={gateway:[w*.5,34],users:[w*.2,104],orders:[w*.65,104],inventory:[w*.42,188],payments:[w*.8,188]};
  const palette={healthy:'#40c8a4',degraded:'#f5bd65',failed:'#f87986',unknown:'#6c7e96',observed:'#81aaf6'};
  const observed=new Map(data.edges.map(e=>[e.source+'>'+e.target,e]));
  const all=new Map(data.expected_edges.map(e=>[e.source+'>'+e.target,e]));
  for(const e of data.edges)all.set(e.source+'>'+e.target,e);
  for(const [key,e] of all) {
    const a=pos[e.source],b=pos[e.target];if(!a||!b)continue;
    const stat=observed.get(key),color=stat?(stat.errors?'#f87986':'#40c8a4'):'#41546a';
    const angle=Math.atan2(b[1]-a[1],b[0]-a[0]),x=b[0]-Math.cos(angle)*26,y=b[1]-Math.sin(angle)*26;
    c.strokeStyle=color;c.lineWidth=1.7;c.setLineDash(stat?[]:[4,5]);c.beginPath();c.moveTo(a[0],a[1]);c.lineTo(x,y);c.stroke();c.setLineDash([]);
    c.fillStyle=color;c.beginPath();c.moveTo(x,y);c.lineTo(x-9*Math.cos(angle-.45),y-9*Math.sin(angle-.45));c.lineTo(x-9*Math.cos(angle+.45),y-9*Math.sin(angle+.45));c.closePath();c.fill();
    if(stat){const label=fmt(stat.p95_ms,' ms');c.font='10px system-ui';c.textAlign='center';c.fillStyle='#0d1726';c.fillRect((a[0]+b[0])/2-29,(a[1]+b[1])/2-9,58,15);c.fillStyle='#c4d4e6';c.fillText(label,(a[0]+b[0])/2,(a[1]+b[1])/2+2)}
  }
  for(const n of data.nodes){
    const p=pos[n.id];if(!p)continue;const width=Math.min(100,w*.23);
    c.fillStyle='#172b40';c.strokeStyle=palette[n.status]||palette.unknown;c.lineWidth=1.5;c.beginPath();c.roundRect(p[0]-width/2,p[1]-18,width,36,7);c.fill();c.stroke();c.fillStyle='#ecf2fb';c.font='12px system-ui';c.textAlign='center';c.fillText(n.id,p[0],p[1]+4);
  }
}
function trend(data){
 const[c,w,h]=canvas('trend'),points=data.filter(x=>x.p95_ms!=null);
 if(!points.length){c.fillStyle='#94a6bc';c.font='13px system-ui';c.textAlign='center';c.fillText('Generate traffic to see latency',w/2,h/2);return}
 const L=45,R=w-20,T=20,B=h-30,max=Math.max(500,...points.map(x=>x.p95_ms))*1.1;
 c.font='10px system-ui';c.textAlign='right';for(let i=0;i<5;i++){let y=B-(B-T)*i/4;c.strokeStyle='#26354a';c.beginPath();c.moveTo(L,y);c.lineTo(R,y);c.stroke();c.fillStyle='#94a6bc';c.fillText(Math.round(max*i/4),L-5,y+3)}
 c.strokeStyle='#40c8a4';c.lineWidth=2;c.beginPath();points.forEach((p,i)=>{let x=points.length===1?(L+R)/2:L+(R-L)*i/(points.length-1),y=B-(B-T)*p.p95_ms/max;i?c.lineTo(x,y):c.moveTo(x,y)});c.stroke();
 c.fillStyle='#40c8a4';points.forEach((p,i)=>{let x=points.length===1?(L+R)/2:L+(R-L)*i/(points.length-1),y=B-(B-T)*p.p95_ms/max;c.beginPath();c.arc(x,y,3,0,Math.PI*2);c.fill()});
 c.fillStyle='#94a6bc';c.textAlign='left';c.fillText(new Date(points[0].ts*1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}),L,h-8);
 if(points.length>1){c.textAlign='right';c.fillText(new Date(points.at(-1).ts*1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}),R,h-8)}
}
let latest=null,pre={};
function render(data){
 latest=data;const s=data.summary;
 for(const [id,key,suffix] of [['count','count',''],['p95','p95_ms',' ms'],['error','error_rate','%'],['sli','sli_pct','%']])$(id).textContent=fmt(s[key],suffix);
 $('edges').textContent=data.graph.edges.length+' observed';
 graph(data.graph);trend(data.trends);
 $('critical').textContent=data.graph.critical_path.length?'Estimated critical path: '+data.graph.critical_path.join(' → ')+' · '+fmt(data.graph.critical_path_estimated_ms,' ms')+(data.graph.cycles.length?' · Cycle detected':''):'Generate traffic to discover edges.';
 $('budget').textContent='Error budget remaining: '+fmt(s.error_budget_remaining_pct,'%')+' · '+data.window_minutes+' minute window';
 $('causes').replaceChildren();
 const findings=[...data.suspected_root_causes.map(e=>e.source+' → '+e.target+' · '+fmt(e.error_rate,'% errors')),...data.anomalies.map(a=>a.edge+' · latency anomaly ('+a.recent_avg_ms+' ms)')];
 for(const str of findings.length?findings:['No failures or latency anomalies observed.']){const p=document.createElement('div');p.textContent=str;$('causes').append(p)}
 $('spans').replaceChildren();
 for(const span of data.latest_spans){const row=document.createElement('tr');
  for(const value of [new Date(span.ts*1000).toLocaleTimeString(),span.source,span.target,fmt(span.duration_ms,' ms'),span.status]){const td=document.createElement('td');td.textContent=value;row.append(td)}
  const td=document.createElement('td'),btn=document.createElement('button');btn.textContent=span.trace_id.slice(0,8);btn.onclick=async()=>{try{const id=encodeURIComponent(span.trace_id);const [rows,diagnosis]=await Promise.all([api('/api/traces/'+id),api('/api/diagnostics/trace/'+id)]);$('trace').hidden=false;$('trace').textContent=JSON.stringify(rows,null,2);renderTrace(diagnosis)}catch(e){say(e.message)}};td.append(btn);row.append(td);$('spans').append(row);
 }
}
function renderTrace(d) {
 const el=$('traceDiagnosis');el.hidden=false;el.replaceChildren();
 const heading=document.createElement('h3');heading.textContent='Trace '+d.state+' · root duration '+fmt(d.root_request_ms,' ms');el.append(heading);
 const max=Math.max(1,...d.timeline.map(x=>x.duration_ms+(x.start_ms||0)));
 for(const x of d.timeline){const row=document.createElement('div');row.className='trace-line';const left=document.createElement('div');left.textContent=x.source+' → '+x.target;const bar=document.createElement('span');bar.className='trace-bar'+(x.status>=400?' failed':'');bar.style.width=Math.max(1,100*x.duration_ms/max)+'%';bar.style.marginLeft=Math.max(0,100*(x.start_ms||0)/max)+'%';left.append(bar);const right=document.createElement('span');right.textContent=fmt(x.duration_ms,' ms')+' / '+x.status;row.append(left,right);el.append(row)}
 const note=document.createElement('p');note.textContent=d.failure_origin?.length?'Failure lead: '+d.failure_origin.map(x=>x.target+' ('+(x.error_kind||'HTTP '+x.status)+')').join(', '):'No failure lead in this observed trace.';el.append(note);
}
function renderDiagnostics(d,res,endpoints){
 $('slo').replaceChildren();
 for(const item of d.slo_windows){const tr=document.createElement('tr');for(const value of [item.minutes+' min',item.count,fmt(item.sli_pct,'%'),fmt(item.burn_rate,'×'),item.confidence_95?fmt(item.confidence_95.low_pct,'%')+' – '+fmt(item.confidence_95.high_pct,'%'):'—']){const td=document.createElement('td');td.textContent=value;tr.append(td)}$('slo').append(tr)}
 $('collector').replaceChildren();
 for(const [k,v] of Object.entries({Accepted:d.collector.accepted,Persisted:d.collector.persisted,Pending:d.collector.pending,Dropped:d.collector.dropped,'Write failures':d.collector.write_failed,Mode:d.collector.mode})){const a=document.createElement('article'),b=document.createElement('strong'),c=document.createElement('small');b.textContent=v;c.textContent=k;a.append(b,c);$('collector').append(a)}
 $('incidentSummary').textContent=d.incidents.traces+' observed traces · '+d.incidents.failed_root_traces+' failed · '+d.incidents.partial_traces+' partial. '+(d.incidents.failure_leads.length?d.incidents.failure_leads.map(x=>x.source+' → '+x.target+' ('+x.kind+', '+x.count+' traces)').join('; '):'No observed failure leads.');
 $('breakerStates').replaceChildren();
 for(const [name,b] of Object.entries(res?.dependencies||{})){const row=document.createElement('div');row.className='state-line';const a=document.createElement('span'),v=document.createElement('strong');a.textContent=name+' · '+b.rejected+' short circuits';v.className=b.state;v.textContent=b.state;row.append(a,v);$('breakerStates').append(row)}
 if(!res)$('breakerStates').textContent='Orders service unavailable';else {if(!res.enabled)$('breakerStates').textContent='Circuit breakers disabled for experiment.';if(res.telemetry_emitter){const line=document.createElement('p');const e=res.telemetry_emitter;line.textContent='Orders telemetry transport: '+e.mode+' · '+e.sent+' delivered · '+e.pending+' pending · '+(e.dropped+e.failed)+' lost/rejected';$('breakerStates').append(line)}}
 $('endpointHealth').replaceChildren();
 for(const e of endpoints){const row=document.createElement('div');row.className='state-line';const a=document.createElement('span'),v=document.createElement('span');a.textContent=e.endpoint;v.textContent=fmt(e.p95_ms,' ms')+' P95 · '+fmt(e.error_rate,'%')+' errors';row.append(a,v);$('endpointHealth').append(row)}
 $('export').href='/api/export/telemetry.csv?minutes='+$('window').value;
}
let refreshing=false;
async function refresh(){
 if(refreshing)return;refreshing=true;
 try{const [data,runs,diag,res]=await Promise.all([api('/api/overview?minutes='+$('window').value),api('/api/runs'),api('/api/diagnostics?minutes='+$('window').value),api('/api/resilience').catch(()=>null)]);render(data);renderDiagnostics(diag,res,data.endpoints);$('runs').replaceChildren();
  for(const r of runs.slice(0,6)){const div=document.createElement('div');div.className='run';const a=document.createElement('div');a.textContent=r.scenario+' · '+r.users+' virtual users';const info=document.createElement('small');info.textContent=r.metrics?fmt(r.metrics['Request Count'])+' requests · P95 '+fmt(r.metrics['95%'],' ms')+' · '+fmt(r.metrics['Failure Count'])+' failures':r.started_at;a.append(info);const status=document.createElement('span');status.className='status';status.textContent=r.status;div.append(a,status);$('runs').append(div)}
  if(!runs.length)$('runs').textContent='No completed or running tests.';
  const completed=runs.filter(r=>r.status==='completed'&&r.metrics&&r.metrics['95%']!=null);
  if(completed.length>=2){const a=completed[0],b=completed[1],delta=a.metrics['95%']-b.metrics['95%'];const compare=document.createElement('p');compare.className='detail';compare.textContent='Latest vs previous run: P95 '+(delta>=0?'+':'')+fmt(delta,' ms')+' ('+a.scenario+' vs '+b.scenario+'). Compare like-for-like scenarios for regression conclusions.';$('runs').append(compare)}
  $('run').disabled=runs.some(r=>r.status==='running');
 }catch(e){say('Gateway unavailable: '+e.message)}finally{refreshing=false}
}
function displayPreset(){const p=pre[$('mode').value];$('preset').textContent=p?p.users+' virtual users · '+p.rate+' users/sec spawn rate · up to '+p.duration+' sec':''}
$('window').onchange=refresh;$('mode').onchange=displayPreset;
$('sample').onclick=async()=>{const b=$('sample');b.disabled=true;say('Generating 8 synthetic requests…');const results=await Promise.allSettled(Array.from({length:8},(_,i)=>api(i%3?'/api/orders':'/api/users')));say(results.filter(x=>x.status==='fulfilled').length+' of 8 requests succeeded.');b.disabled=false;await refresh()};
$('run').onclick=async()=>{try{await post('/api/runs/'+$('mode').value,{});say('Locust test started. Results will appear when finished.');await refresh()}catch(e){say(e.message)}};
async function fault(reset){try{const delay=reset?0:Number($('delay').value);if(!Number.isInteger(delay)||delay<0||delay>2500)throw new Error('Delay must be 0–2500 ms.');await post('/api/fault/'+$('service').value,{latency_ms:delay,fail:reset?false:$('fail').checked});say(reset?'Service reset.':'Fault applied. Generate traffic to observe its impact.')}catch(e){say(e.message)}}
$('inject').onclick=()=>fault(false);$('reset').onclick=()=>fault(true);
$('impact').onclick=async()=>{try{const d=await api('/api/impact/'+$('service').value+'?minutes='+$('window').value);$('impactResult').textContent='Potential upstream callers: '+(d.affected_callers.join(', ')||'none observed')+'. '+d.note}catch(e){say(e.message)}};
window.addEventListener('resize',()=>{if(latest){graph(latest.graph);trend(latest.trends)}});
(async()=>{try{pre=await api('/api/presets');for(const mode of Object.keys(pre)){const o=document.createElement('option');o.value=mode;o.textContent=mode[0].toUpperCase()+mode.slice(1);$('mode').append(o)}displayPreset();say('Connected · refreshes every 5 seconds');await refresh()}catch(e){say(e.message)}})();
loadEvidence();
setInterval(refresh,5000);

async function loadEvidence(){
 try{
  const d=await api('/api/evidence'),c=d.comparison;
  if(c){
   $('benchmarkComparison').replaceChildren();
   for(const [label,key,suffix] of [['Requests','requests',''],['Failed','failures',''],['Failure rate','error_pct','%'],['P95','p95_ms',' ms'],['Throughput','rps',' req/s']]){
    const row=document.createElement('tr');for(const val of [label,fmt(c.baseline_metrics[key],suffix),fmt(c.metrics[key],suffix)]){const cell=document.createElement('td');cell.textContent=val;row.append(cell)}$('benchmarkComparison').append(row)
   }
   const failed=c.checks.filter(x=>!x.passed).map(x=>x.name);$('gateVerdict').textContent='Quality gate: '+c.verdict+(failed.length?' · Failed: '+failed.join(', '):'')+'. Short local trial; not a production capacity claim.';$('gateVerdict').style.color=c.verdict==='PASS'?'#40c8a4':'#f5bd65';
  }
  const b=d.persistence;if(b)$('microbenchmark').textContent=fmt(b.buffered_vs_sync_ratio,'×')+' median committed events/sec · '+fmt(b.median_committed_events_per_second.sync)+' → '+fmt(b.median_committed_events_per_second.buffered)+' spans/sec. Isolated SQLite test, not HTTP throughput.';
  const s=d.smoke_gate;if(s)$('smokeGate').textContent=s.verdict+' · '+s.metrics.requests+' requests · '+s.metrics.failures+' failures · '+fmt(s.metrics.p95_ms,' ms')+' P95.';
  const f=d.chaos;if(f)$('chaosEvidence').textContent=f.status.toUpperCase()+' · payment breaker opened and recovered in '+fmt(f.observed_recovery_after_reset_s,' seconds')+' after reset.';
 }catch(e){$('microbenchmark').textContent='Benchmark records unavailable.'}
}

async function loadDevice(){
 const status=$('deviceProfileStatus'),metrics=$('deviceMetrics'),events=$('deviceEvents');
 try{
  const d=await api('/api/device-profile');metrics.replaceChildren();events.replaceChildren();
  if(!d.available){status.textContent=d.note;return}
  const m=d.summary.metrics,b=d.summary.battery;
  status.textContent=d.inventory.os_family+' '+d.inventory.release+' · '+d.inventory.logical_cpus+' logical CPUs · '+d.summary.sample_count+' samples';
  for(const [label,value] of [['Mean CPU',fmt(m.system_cpu_pct.mean,'%')],['P95 CPU',fmt(m.system_cpu_pct.p95,'%')],['Mean memory',fmt(m.memory_used_pct.mean,'%')],['Disk read/s',fmt(m.read_bytes_per_s.mean,' B')],['Collector RSS',fmt(m.collector_process_rss_bytes.mean==null?null:m.collector_process_rss_bytes.mean/1048576,' MiB')],['Battery',b.available_samples?fmt(b.charge_pct.mean,'%'):'Unavailable']]){
   const a=document.createElement('article'),x=document.createElement('strong'),y=document.createElement('small');x.textContent=value;y.textContent=label;a.append(x,y);metrics.append(a)
  }
  const w=d.windows_events;
  events.textContent=w?.available?w.sampled+' sampled System warnings/errors/critical events; '+w.groups.slice(0,3).map(g=>g.provider+' #'+g.event_id+' ('+g.count+')').join('; ')+(w.limit_reached?' · Query cap reached.':''):w?.reason||'Windows event-log query not requested.';
 }catch(e){status.textContent='Device capture unavailable: '+e.message}
}
$('deviceRefresh').onclick=loadDevice;loadDevice();
