'use strict';
const $ = (id) => document.getElementById(id);
const names = {home:'实验工作台', matches:'对局与回放', batch:'批量评测', agents:'策略库', rules:'规则与校准'};
const state = {status:null, matches:[], mapKey:'arena', maps:new Map(), agents:[], job:null,
  replay:null, match:null, frame:0, sound:false, audioContext:null, lastAudioTick:-1, playing:false, playbackTime:0, lastAnimation:0, backgrounds:new Map()};
const esc = (s) => String(s??'').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const clock = (seconds) => {const s=Math.max(0,Math.floor(seconds));return `${String(Math.floor(s/60)).padStart(2,'0')}:${String(s%60).padStart(2,'0')}`;};
const labelMap = key => state.status?.maps.find(m=>m.id===key)?.name || key;
const labelAgent = key => state.agents.find(a=>a.id===key)?.name || key;

async function api(path, payload) {
  const res=await fetch(path, payload===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  const data=await res.json();if(!res.ok)throw new Error(data.error||`请求失败：${res.status}`);return data;
}

let toastTimer;
function toast(text) {$('toast').textContent=text;$('toast').classList.remove('hidden');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.add('hidden'),5000);}

function route() {
  const view=location.hash.slice(1)||'home';const key=names[view]?view:'home';
  document.querySelectorAll('.view').forEach(el=>el.classList.toggle('hidden',el.id!==`view-${key}`));
  document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('active',a.dataset.view===key));
  $('page-title').textContent=names[key];
  if(key!=='matches')state.playing=false;
  requestAnimationFrame(()=>{if(key==='home')drawPreview();if(key==='matches'&&state.replay)drawReplay();});
  window.scrollTo({top:0,behavior:'instant'});
}

async function load() {
  try {
    const [status,matches]=await Promise.all([api('/api/status'),api('/api/matches')]);
    state.status=status;state.agents=status.agents;state.matches=matches;
    $('connection-error').classList.add('hidden');populateAgents();renderStats();renderMatches();renderAgentCards();
    $('map-tabs').innerHTML=status.maps.map(m=>`<button type="button" class="map-tab ${m.id===state.mapKey?'active':''}" data-map="${esc(m.id)}">${esc(m.id==='arena'?'训练场':m.name)}</button>`).join('');
    $('batch-map').innerHTML=status.maps.map(m=>`<option value="${esc(m.id)}">${esc(m.name)}</option>`).join('');
    await selectMap(state.mapKey);
  } catch(e) {$('connection-error').textContent=`本地服务连接失败：${e.message}。请确认 server.py 正在运行。`;$('connection-error').classList.remove('hidden');}
}

function populateAgents() {
  for(const id of ['team0','team1','batch-candidate','batch-reference']) {
    const old=$(id).value;
    $(id).innerHTML=state.agents.map(a=>`<option value="${esc(a.id)}">${esc(a.name)}</option>`).join('');
    $(id).value=state.agents.some(a=>a.id===old)?old:(id==='team1'||id==='batch-reference'?'cautious':'baseline');
  }
}

function renderStats() {
  const complete=state.matches.filter(m=>m.status==='completed');
  const rounds=complete.reduce((n,m)=>n+m.rounds.length,0);
  const faults=state.matches.reduce((n,m)=>n+m.players.reduce((k,p)=>k+p.faults,0),0);
  const rows=[['已完成对局',complete.length,'场','只统计完整终局','▷'],['累计评测回合',rounds,'回合','快速／完整时钟分别留痕','◫'],['可用地图',state.status.maps.length,'张','5 张官方粗图 + 1 张训练场','◇'],['策略故障',faults,'次','保留失败与异常记录','⌁']];
  $('stats-grid').innerHTML=rows.map(([label,value,unit,foot,icon])=>`<div class="stat"><div class="stat-label">${label}<span>${icon}</span></div><div class="stat-value">${value}<small>${unit}</small></div><div class="stat-foot">${foot}</div></div>`).join('');
  $('nav-match-count').textContent=state.matches.length;
}

function matchRows(rows) {
  if(!rows.length)return '<div class="empty-state"><span>▷</span><h3>第一场实验，从这里开始</h3><p>运行本地对局后，结果与回放会保存在这里。</p></div>';
  return rows.map(m=>`<div class="match-row"><div class="match-main"><div class="map-mini">${esc(m.map==='arena'?'F':m.map[0].toUpperCase())}</div><div><h3>${esc(labelMap(m.map))} <span class="status-chip ${m.status==='completed'?'':'failed'}">${m.status==='completed'?'已完成':m.status==='cancelled'?'已取消':'未完成'}</span></h3><small>${esc(labelAgent(m.team_agents[0]))} / ${esc(labelAgent(m.team_agents[1]))} · seed ${m.seed} · ${esc(m.engine_version||'旧版记录，请查版本清单')}</small></div></div><div class="match-score">${m.round_wins.join(' : ')}</div><div class="match-time">${new Date(m.completed_at*1000).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false})}<small>${m.preset==='quick'?'快速检查':'完整时钟'} · ${m.wall_seconds.toFixed(2)}s 墙钟</small></div>${m.recorded?`<button data-replay="${m.id}">查看回放 ↗</button>`:'<span class="status-chip">批量摘要</span>'}</div>`).join('');
}

function renderMatches() {$('recent-matches').innerHTML=matchRows(state.matches.slice(0,4));$('all-matches').innerHTML=matchRows(state.matches);}

async function getMap(key) {if(!state.maps.has(key))state.maps.set(key,await api('/api/maps/'+encodeURIComponent(key)));return state.maps.get(key);}

async function selectMap(key) {
  state.mapKey=key;
  document.querySelectorAll('[data-map]').forEach(b=>b.classList.toggle('active',b.dataset.map===key));
  $('map-name').textContent=labelMap(key);$('map-source').textContent=key==='arena'?'自建训练地图':'官方粗粒度地图';
  const map=await getMap(key);
  $('map-caption').textContent=key==='arena'?'用较小的训练场先检查策略与规则流程。':`候选楼层导航 · ${map.local_diagnostics.component_count} 个连通分量 · ${map.local_diagnostics.multi_layer_xy ?? 0} 个多层格。几何：${map.local_diagnostics.geometry?.kind||'coarse'}；${map.local_diagnostics.geometry?.descriptor_available?'缺 '+map.local_diagnostics.geometry.assets_missing.length+' 份引用资源':'原始网格描述未导入'}。路径失败不代表官方不可达。`;
  drawPreview();
}

function mapTransform(canvas,map) {
  const rect=canvas.getBoundingClientRect();if(!rect.width||!rect.height)return null;
  const dpr=Math.min(window.devicePixelRatio||1,2),width=Math.round(rect.width*dpr),height=Math.round(rect.height*dpr);
  if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height;}
  const b=map.bounds;const spanX=b.max[0]-b.min[0],spanY=b.max[1]-b.min[1];
  const margin=22*dpr,scale=Math.min((width-2*margin)/spanX,(height-2*margin)/spanY);
  const x0=(width-spanX*scale)/2,y0=(height-spanY*scale)/2;
  return {width,height,dpr,scale,project:(x,y)=>[x0+(x-b.min[0])*scale,height-y0-(y-b.min[1])*scale]};
}

function background(canvas,map,t) {
  const key=`${map.map_id}:${t.width}:${t.height}`;
  if(state.backgrounds.has(key))return state.backgrounds.get(key);
  const base=document.createElement('canvas');base.width=t.width;base.height=t.height;const c=base.getContext('2d');
  c.fillStyle='#eef1e7';c.fillRect(0,0,t.width,t.height);
  c.strokeStyle='#dfe6d6';c.lineWidth=.5*t.dpr;
  for(let x=0;x<t.width;x+=24*t.dpr){c.beginPath();c.moveTo(x,0);c.lineTo(x,t.height);c.stroke();}
  for(let y=0;y<t.height;y+=24*t.dpr){c.beginPath();c.moveTo(0,y);c.lineTo(t.width,y);c.stroke();}
  const grid=map.walkable_surface_candidates,size=grid.cell_size_m;
  c.fillStyle='#fbfcf7';
  for(const [gx,gy] of grid.cells){const [x,y]=t.project(grid.origin_xy[0]+gx*size,grid.origin_xy[1]+(gy+1)*size);c.fillRect(x,y,size*t.scale+.4,size*t.scale+.4);}
  c.fillStyle='#c8d3bc';c.strokeStyle='#b7c7a9';c.lineWidth=.5*t.dpr;
  for(const wall of map.wall_cover_contours){const polygon=wall.polygon_xy;if(!polygon.length)continue;c.beginPath();polygon.forEach((p,i)=>{const [x,y]=t.project(...p);i?c.lineTo(x,y):c.moveTo(x,y);});c.closePath();c.fill();c.stroke();}
  for(const site of map.bombsites){const [x,y]=t.project(...site.center);c.fillStyle='#d9c89b20';c.strokeStyle='#b5a577';c.lineWidth=1*t.dpr;c.setLineDash([3*t.dpr,3*t.dpr]);c.beginPath();c.arc(x,y,site.radius_m*t.scale,0,Math.PI*2);c.fill();c.stroke();c.setLineDash([]);c.fillStyle='#a49465';c.font=`600 ${11*t.dpr}px ui-monospace,monospace`;c.textAlign='center';c.textBaseline='middle';c.fillText(site.id,x,y);}
  if(state.backgrounds.size>15)state.backgrounds.clear();state.backgrounds.set(key,base);return base;
}

function paint(canvas,map,frame=null,events=[]) {
  const t=mapTransform(canvas,map);if(!t)return;const c=canvas.getContext('2d');c.drawImage(background(canvas,map,t),0,0);
  if(!frame){for(const z of map.spawn_zones){const color=z.side==='attack'?'#3f7e65':'#d78665';for(const pad of z.pads.slice(0,5)){const [x,y]=t.project(...pad.position);c.beginPath();c.arc(x,y,2.7*t.dpr,0,Math.PI*2);c.fillStyle=color;c.fill();c.strokeStyle='#ffffff';c.lineWidth=t.dpr;c.stroke();}}return;}
  const effects=frame.effects||{};
  for(const fire of effects.fires||[]){const [x,y]=t.project(...fire.center);c.fillStyle='#db885c66';c.beginPath();c.arc(x,y,fire.radius*t.scale,0,Math.PI*2);c.fill();}
  for(const smoke of effects.smokes||[]){const [x,y]=t.project(...smoke.center);c.fillStyle='#9eaca699';c.strokeStyle='#7e8e8799';c.beginPath();c.arc(x,y,(smoke.current_radius||0)*t.scale,0,Math.PI*2);c.fill();c.stroke();}
  for(const projectile of effects.projectiles||[]){const [x,y]=t.project(...projectile.position);c.fillStyle=projectile.kind==='flashbang'?'#f1cf76':'#6a867c';c.beginPath();c.arc(x,y,2.8*t.dpr,0,Math.PI*2);c.fill();}
  for(const item of frame.world_items||[]){const [x,y]=t.project(...item.position);c.strokeStyle='#b59550';c.strokeRect(x-2*t.dpr,y-2*t.dpr,4*t.dpr,4*t.dpr);}
  for(const e of events){if(e.type!=='fire'||e.match_tick>frame.match_tick||e.match_tick<frame.match_tick-10)continue;const a=t.project(...e.from),b=t.project(...e.to);c.strokeStyle=e.player<5?'#478c5f77':'#db8c6577';c.lineWidth=t.dpr;c.beginPath();c.moveTo(...a);c.lineTo(...b);c.stroke();}
  for(const p of frame.players){const [x,y]=t.project(p.x,p.y),radius=3.5*t.dpr;c.save();c.translate(x,y);c.rotate(p.yaw);if(p.alive){c.fillStyle=p.team===0?'#3e796922':'#ce876022';c.beginPath();c.moveTo(0,0);c.arc(0,0,17*t.dpr,-.45,.45);c.closePath();c.fill();}c.restore();
    if(!p.alive){c.strokeStyle='#b9c2ae';c.lineWidth=1.2*t.dpr;c.beginPath();c.moveTo(x-2*t.dpr,y-2*t.dpr);c.lineTo(x+2*t.dpr,y+2*t.dpr);c.moveTo(x+2*t.dpr,y-2*t.dpr);c.lineTo(x-2*t.dpr,y+2*t.dpr);c.stroke();continue;}
    c.fillStyle=p.team===0?'#316b58':'#cf815f';c.strokeStyle='#fff';c.lineWidth=t.dpr;c.beginPath();c.arc(x,y,radius,0,Math.PI*2);c.fill();c.stroke();c.font=`${7*t.dpr}px ui-monospace,monospace`;c.textAlign='center';c.fillStyle='#fff';c.fillText(String(p.seat+1),x,y+.3*t.dpr);
    c.fillStyle='#cfd9c5';c.fillRect(x-4*t.dpr,y-7*t.dpr,8*t.dpr,t.dpr);c.fillStyle='#527d4c';c.fillRect(x-4*t.dpr,y-7*t.dpr,8*t.dpr*p.hp/100,t.dpr);
    if(p.blind_ticks>0){c.strokeStyle='#eed68b';c.beginPath();c.arc(x,y,6*t.dpr,0,Math.PI*2);c.stroke();}
    if(p.carrying_bomb){c.strokeStyle='#beaa67';c.lineWidth=1.4*t.dpr;c.strokeRect(x+3*t.dpr,y+2*t.dpr,4*t.dpr,4*t.dpr);}
  }
  if(frame.bomb.position&&['planted','world'].includes(frame.bomb.state)){const [x,y]=t.project(...frame.bomb.position);c.fillStyle=frame.bomb.state==='planted'?'#bc7555':'#a99b69';c.fillRect(x-3*t.dpr,y-3*t.dpr,6*t.dpr,6*t.dpr);if(frame.bomb.state==='planted'){c.strokeStyle='#c7865c77';c.lineWidth=t.dpr;c.beginPath();c.arc(x,y,10*t.dpr,0,Math.PI*2);c.stroke();}}
}

function drawPreview(){const map=state.maps.get(state.mapKey);if(map)paint($('map-preview'),map);}

async function startMatch(event) {
  event.preventDefault();if(state.job){toast('请先等待当前任务完成或取消。');return;}
  const button=$('run-match');button.disabled=true;
  try {const job=await api('/api/matches',{config:{map:state.mapKey,preset:$('preset').value,seed:Number($('seed').value)},teams:[$('team0').value,$('team1').value]});watchJob(job,'match');}
  catch(e){toast(e.message);}finally{button.disabled=false;}
}

async function watchJob(job,kind) {
  state.job={...job,kind};$('job-tray').classList.remove('hidden');$('job-title').textContent=kind==='batch'?'成对批量评测进行中':'本地对局运行中';
  $('job-progress').textContent='正在准备地图、策略与证据文件…';
  for(;;){
    try{
      const row=await api('/api/jobs/'+job.id),p=row.progress||{};
      if(kind==='batch'&&p.total)$('job-progress').textContent=`已完成 ${p.completed}/${p.total} 场 · 候选平均得分 ${p.candidate_score}`;
      if(kind==='match'&&p.decisions)$('job-progress').textContent=`第 ${p.round} 回合 · ${p.round_wins.join(' : ')} · 模拟 ${clock(p.sim_seconds)} / 墙钟 ${p.wall_seconds}s`;
      if(['completed','cancelled','failed','incomplete'].includes(row.status)){
        state.job=null;$('job-tray').classList.add('hidden');await load();
        if(row.status==='failed'){toast('任务失败：'+row.error);return;}
        if(kind==='batch'){renderBatch(row.result);toast(row.status==='completed'?'批量评测已保存':'批量评测已取消');}
        else if(row.status==='completed'){toast('对局完成，回放与十席日志已保存。');await openReplay(row.result.id);}
        else toast('任务已停止；不完整记录已保留。');
        return;
      }
    }catch(e){toast('获取进度失败：'+e.message);state.job=null;$('job-tray').classList.add('hidden');return;}
    await new Promise(r=>setTimeout(r,600));
  }
}

async function openReplay(id) {
  try{
    state.playing=false;$('replay-play').textContent='▶';toast('正在载入真实回放…');
    const [match,replay]=await Promise.all([api('/api/matches/'+id),api('/api/matches/'+id+'/replay')]);
    const map=await getMap(match.map);state.match=match;state.replay=replay;state.replay.map=map;
    state.frame=0;state.playbackTime=0;state.lastAudioTick=-1;$('replay-panel').classList.remove('hidden');location.hash='matches';route();
    $('replay-title').textContent=labelMap(match.map)+' · '+match.round_wins.join(' : ');
    $('replay-teams').textContent=match.team_agents.map(labelAgent).join('  /  ')+' · '+(match.engine_version||'旧版记录，见版本清单');
    $('replay-slider').max=replay.frames.length-1;$('replay-slider').value=0;
    $('replay-round').innerHTML=match.rounds.map(r=>`<option value="${r.round_index}">第 ${r.round_index+1} 回合</option>`).join('');
    $('scoreboard').innerHTML=`<table class="scoreboard"><thead><tr><th>席位 / 队伍</th><th>击杀</th><th>死亡</th><th>助攻</th><th>伤害</th><th>故障</th></tr></thead><tbody>${match.players.map(p=>`<tr><td><span class="color-swatch">${p.team===0?'◉':'◉'}</span> #${p.seat+1} · 队伍 ${p.team+1}</td><td>${p.kills}</td><td>${p.deaths}</td><td>${p.assists}</td><td>${Math.round(p.damage)}</td><td>${p.faults}</td></tr>`).join('')}</tbody></table>`;
    const exports=[['公开帧','public-frames.jsonl.gz'],['公开事件','public-events.jsonl'],['场景地图','public-static.json'],['版本清单','manifest.json']];
    $('export-buttons').innerHTML=exports.map(([name,file])=>`<a href="/api/matches/${id}/download?file=${file}">${name} ↓</a>`).join('');
    $('export-seat').innerHTML=Array.from({length:10},(_,i)=>`<option value="${i}">#${i+1} · 队伍 ${i<5?1:2}</option>`).join('');
    drawReplay();$('replay-panel').scrollIntoView({behavior:'smooth',block:'start'});
  }catch(e){toast('无法打开回放：'+e.message);}
}

const eventLabel = e => ({round_start:`第 ${e.round_index+1} 回合开始`,round_end:`队伍 ${e.round_winner+1} 获胜 · ${{timeout:'时间耗尽',elimination:'全歼对手',defuse:'拆除成功',bomb_explode:'炸弹爆炸'}[e.reason]||e.reason}`,plant_start:`#${e.player+1} 开始安包`,plant_complete_detail:`#${e.player+1} 在 ${e.site} 安包完成`,defuse_start:`#${e.player+1} 开始拆弹`,defuse_complete_detail:`#${e.player+1} 拆弹完成`,kill:`#${(e.killer??e.attackers?.[0]??-1)+1} → #${e.target+1}`,fault:`#${e.seat+1} 策略故障`,side_swap:'交换攻守',match_end:'对局结束'}[e.type]||e.type);

function playAudioEvents(events,tick){
  if(!state.sound||!state.playing||!state.audioContext){state.lastAudioTick=tick;return;}
  const types={gunfire:[120,.025],footstep:[75,.015],flash_exploded:[1600,.035],he_exploded:[50,.08],bomb_beep:[800,.06],bomb_beep_fast:[1000,.05],smoke_bloom:[220,.04],grenade_bounce:[450,.015]};
  const selected=events.filter(e=>e.type==='audio'&&e.match_tick>state.lastAudioTick&&e.match_tick<=tick&&e.match_tick>=tick-6).slice(-4);
  for(const event of selected){const [frequency,duration]=types[event.sound]||[330,.02],ctx=state.audioContext,osc=ctx.createOscillator(),gain=ctx.createGain();osc.frequency.value=frequency;gain.gain.setValueAtTime(.025,ctx.currentTime);gain.gain.exponentialRampToValueAtTime(.001,ctx.currentTime+duration);osc.connect(gain);gain.connect(ctx.destination);osc.start();osc.stop(ctx.currentTime+duration);}
  state.lastAudioTick=tick;
}

function drawReplay(){
  if(!state.replay)return;const r=state.replay,f=r.frames[state.frame];if(!f)return;
  paint($('replay-canvas'),r.map,f,r.events);playAudioEvents(r.events,f.match_tick);$('replay-score').textContent=f.round_wins.join(' : ');
  $('replay-phase').textContent=`R${f.round_index+1} · ${{buy:'购买阶段',live:'回合进行中',post:'回合结束',finished:'对局结束'}[f.phase]}`;
  $('replay-time').textContent=`${clock(f.t)} / ${clock(r.frames.at(-1).t)}`;
  $('replay-slider').value=state.frame;$('replay-round').value=f.round_index;
  const key=r.events.filter(e=>e.match_tick<=f.match_tick&&['kill','plant_start','plant_complete_detail','defuse_start','defuse_complete_detail','round_start','round_end','side_swap','fault','match_end'].includes(e.type)).slice(-12).reverse();
  $('replay-events').innerHTML=key.map(e=>`<div class="event-row"><small>${clock(e.match_tick/60)} · R${e.round_index+1}</small>${esc(eventLabel(e))}</div>`).join('')||'<div class="event-row">等待回合开始</div>';
}

function animate(time){
  if(state.playing&&state.replay){
    if(state.lastAnimation){const dt=Math.min(.15,(time-state.lastAnimation)/1000);state.playbackTime+=dt*Number($('replay-speed').value);
      const frames=state.replay.frames;while(state.frame<frames.length-1&&frames[state.frame+1].t<=state.playbackTime)state.frame++;
      drawReplay();if(state.frame===frames.length-1){state.playing=false;$('replay-play').textContent='▶';}}
    state.lastAnimation=time;
  }else state.lastAnimation=0;
  requestAnimationFrame(animate);
}

function renderAgentCards(){
  $('agent-grid').innerHTML=state.agents.map((a,i)=>`<article class="card agent-card"><span class="badge ${a.kind==='builtin'?'teal':'neutral'}">${a.kind==='builtin'?'规则策略':'PYTHON'}</span><span class="agent-symbol">${['⌘','◈','↗','⟐'][i%4]}</span><h3>${esc(a.name)}</h3><p>${esc(a.description)}</p><small>${a.sha256?'SHA-256 '+esc(a.sha256):Object.entries(a.params||{}).map(([k,v])=>`${esc(k)}=${esc(v)}`).join(' · ')}</small></article>`).join('');
}

async function startBatch(event){
  event.preventDefault();if(state.job){toast('请先等待当前任务。');return;}
  try{const job=await api('/api/batches',{config:{map:$('batch-map').value,preset:'quick',seed:Number($('batch-seed').value)},teams:[$('batch-candidate').value,$('batch-reference').value],count:Number($('batch-count').value)});watchJob(job,'batch');}
  catch(e){toast(e.message);}
}

function renderBatch(report){
  if(!report?.rows?.length){$('batch-result').innerHTML='<div class="empty-state"><p>没有已完成的对局。</p></div>';return;}
  const valid=report.rows.filter(r=>r.status==='completed'&&r.faults===0),score=valid.reduce((n,r)=>n+r.candidate_score,0)/Math.max(1,valid.length);
  $('batch-result').innerHTML=`<div class="batch-summary"><strong>${(score*100).toFixed(1)}%</strong><span>候选平均得分 · 平局计 0.5</span><p>${valid.length} 场已完成 · 故障 ${report.rows.reduce((n,r)=>n+r.faults,0)} 次<br>仅供本地比较，不是官方胜率。</p><table>${report.rows.map(r=>`<tr><td>seed ${r.seed}</td><td>${r.candidate_team===0?'候选在队伍 1':'候选在队伍 2'}</td><td>${r.rounds0}:${r.rounds1}</td><td>${r.candidate_score}</td></tr>`).join('')}</table><a class="secondary" href="/api/batches/${report.id}/download">导出逐场结果 CSV ↓</a></div>`;
}

async function importAgent(event){
  event.preventDefault();const file=$('agent-file').files[0];if(!file)return;
  try{await api('/api/agents',{name:$('agent-name').value,source:await file.text(),trusted:$('agent-trusted').checked});state.agents=await api('/api/agents');populateAgents();renderAgentCards();$('agent-form').reset();toast('策略已登记，运行时将保存实际源文件与 hash。');}
  catch(e){toast(e.message);}
}

window.addEventListener('hashchange',route);
window.addEventListener('resize',()=>{drawPreview();drawReplay();});
document.addEventListener('click',e=>{const map=e.target.closest('[data-map]');if(map)selectMap(map.dataset.map).catch(e=>toast(e.message));const replay=e.target.closest('[data-replay]');if(replay)openReplay(replay.dataset.replay);});
$('hero-start').addEventListener('click',()=>$('new-match').scrollIntoView({behavior:'smooth'}));
$('refresh-all').addEventListener('click',load);$('matches-refresh').addEventListener('click',load);
$('match-form').addEventListener('submit',startMatch);$('batch-form').addEventListener('submit',startBatch);$('agent-form').addEventListener('submit',importAgent);
$('preset').addEventListener('change',()=>{$('mode-note').textContent=$('preset').value==='quick'?'先得 3 胜／最多 4 回合，包含换边。用于快速检查，不等同官方时长。':'先得 13 胜／最多 24 回合；6 秒购买、115 秒安包前时限、40 秒引信。物理与判定仍是近似实现。';});
$('cancel-job').addEventListener('click',async()=>{if(state.job){try{await api('/api/jobs/'+state.job.id+'/cancel',{});toast('已请求停止，正在保留已产生的记录。');}catch(e){toast(e.message);}}});
$('replay-audio').addEventListener('click',async()=>{try{state.sound=!state.sound;if(state.sound){const AudioCtor=window.AudioContext||window.webkitAudioContext;if(!AudioCtor)throw new Error('此浏览器不支持本地提示音');state.audioContext??=new AudioCtor();await state.audioContext.resume();}else if(state.audioContext){await state.audioContext.suspend();}$('replay-audio').textContent=state.sound?'声音：开':'声音：关';}catch(e){state.sound=false;toast(e.message);}});
$('replay-play').addEventListener('click',()=>{if(!state.replay)return;if(state.frame===state.replay.frames.length-1){state.frame=0;state.playbackTime=0;state.lastAudioTick=-1;}state.playing=!state.playing;$('replay-play').textContent=state.playing?'Ⅱ':'▶';});
$('replay-slider').addEventListener('input',()=>{state.frame=Number($('replay-slider').value);state.playbackTime=state.replay.frames[state.frame].t;state.lastAudioTick=state.replay.frames[state.frame].match_tick;drawReplay();});
$('replay-round').addEventListener('change',()=>{const ri=Number($('replay-round').value);state.frame=state.replay.frames.findIndex(f=>f.round_index===ri);state.playbackTime=state.replay.frames[state.frame].t;state.lastAudioTick=state.replay.frames[state.frame].match_tick;drawReplay();});
$('download-training').addEventListener('click',()=>{if(state.match)location.href=`/api/matches/${state.match.id}/download?file=training-seat${$('export-seat').value}.jsonl.gz`;});
const snapshotButton=document.createElement('button');snapshotButton.className='secondary';snapshotButton.textContent='保存回放图 ↓';snapshotButton.id='save-replay-image';
document.querySelector('.replay-controls').append(snapshotButton);
snapshotButton.addEventListener('click',()=>{
  if(!state.match||!state.replay)return;
  const original=$('replay-canvas'),image=document.createElement('canvas'),dpr=Math.min(devicePixelRatio||1,2);
  image.width=original.width;image.height=original.height+85*dpr;const c=image.getContext('2d');
  c.fillStyle='#f7f8f5';c.fillRect(0,0,image.width,image.height);c.fillStyle='#245e4f';c.font=`600 ${15*dpr}px sans-serif`;
  c.fillText(`FPS LAB · ${labelMap(state.match.map)} · ${$('replay-score').textContent}`,18*dpr,27*dpr);
  c.fillStyle='#7c8c72';c.font=`${9*dpr}px sans-serif`;c.fillText(`本地近似回放 · seed ${state.match.seed} · ${$('replay-time').textContent}`,18*dpr,45*dpr);
  c.drawImage(original,0,58*dpr);c.fillText(`local ${state.match.id} · 非 AGX 比赛结果`,18*dpr,image.height-10*dpr);
  image.toBlob(blob=>{const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`fpslab-${state.match.id}.png`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
});
route();load();requestAnimationFrame(animate);
