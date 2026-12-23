const $=s=>document.getElementById(s), TAU=Math.PI*2, V=THREE.Vector3, vec=(...v)=>new V(...v);
const clamp=(v,a=0,b=1)=>Math.min(b,Math.max(a,v)), smooth=x=>x*x*(3-2*x), mix=(a,b,t)=>a+(b-a)*t;
const path={mute:'M11 4 5 9H2v6h3l6 5z M16 9l6 6m0-6-6 6',sound:'M11 4 5 9H2v6h3l6 5z M15 8q4 4 0 8 M18 5q7 7 0 14',info:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M12 11v5m0-9v.5',pause:'M8 6v12M16 6v12',play:'M7 4l12 8-12 8z',restart:'M4 4v6h6M4 10a8.5 8.5 0 1 1 .7 6',down:'M6 9l6 6 6-6',focus:'M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0 M12 1v5m0 12v5M1 12h5m12 0h5M12 12h.1',expand:'M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6',plus:'M5 12h14M12 5v14',minus:'M5 12h14',x:'M6 6l12 12M18 6 6 18',mouse:'M5 9a7 7 0 0 1 14 0v6a7 7 0 0 1-14 0zM12 6v4',clear:'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7',copy:'M9 9h11v12H9zM15 6V3H4v12h2',term:'M4 5l7 7-7 7m9-1h7'};
function icon(k){return '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="'+(k==='play'?'currentColor':'none')+'" stroke="currentColor" stroke-width="'+(k==='pause'?4:1.75)+'" stroke-linecap="'+(k==='pause'?'butt':'round')+'" stroke-linejoin="round"><path d="'+path[k]+'"/></svg>'}
document.querySelectorAll('[data-i]').forEach(b=>{b.innerHTML=icon(b.dataset.i);if(b.ariaLabel)b.title=b.ariaLabel});
const targets={'cp315-win_arm64':'Python 3.15.0 · Windows ARM64','cp315-win_amd64':'Python 3.15.0 · Windows x64','cp314-win_arm64':'Python 3.14.0 · Windows ARM64','cp314-win_amd64':'Python 3.14.0 · Windows x64'};
for(const [k,v] of Object.entries(targets))$('target').add(new Option(v,k));
const ink='#111a44',blue='#1f4fd8',sun='#ffc629',red='#b3261e';
let muted=true,audio=null;
function sound(f,len=.09){
 if(muted||!audio)return;
 const o=audio.createOscillator(),g=audio.createGain(),a=audio.currentTime;
 o.frequency.value=f;g.gain.setValueAtTime(.0001,a);g.gain.exponentialRampToValueAtTime(.045,a+.012);g.gain.exponentialRampToValueAtTime(.0001,a+len);o.connect(g).connect(audio.destination);o.start();o.stop(a+len+.02)
}
$('sound').onclick=()=>{
 if(!window.AudioContext)return toast('Audio unavailable');
 audio??=new AudioContext();audio.resume();muted=!muted;sound(660,.16);
 $('sound').innerHTML=icon(muted?'mute':'sound');$('sound').title=$('sound').ariaLabel=muted?'Enable sound':'Mute sound';
};
let timer;
function toast(s){$('toast').textContent=s;clearTimeout(timer);timer=setTimeout(()=>$('toast').textContent='',1800)}
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
let paused=reduced,speed=1,time=0,target,active,mode,tick,duration,heading,startYaw,turn,velocity=0,origin,dest,focus=null,cycle=0;
const pos=vec(),forward=()=>vec(Math.sin(heading),0,Math.cos(heading));
// Packages stand where a thread crosses a ring. Threads are counted clockwise from the top.
const SPOKES=24,RINGS=[2.9,5.2,7.6,10.1,12.8,15.7,18.8,22.1,25.6,29.3];
const webAt=(r,spoke)=>vec(r*Math.sin(spoke*TAU/SPOKES),0,-r*Math.cos(spoke*TAU/SPOKES));
const layoutNodes=[['numpy',0,8],['pyarrow',1,5],['duckdb',1,1],['pandas',1,21],['scipy',2,20],['numba',2,18],['orjson',1,16],['lxml',1,13],['grpcio',2,9],['pillow',2,7],['fastapi',3,4],['pygame',0,18]];
const missionProjects=missionKey?document.documentElement.dataset.projects.split(','):[];
const opening=document.documentElement.dataset.target;
if(opening)$('target').value=opening;
if(missionKey){
 $('target').disabled=true;
 $('target').previousElementSibling.hidden=true;
}
function spread(names){
 // Start from an even grid and move each package to the nearest free crossing.
 const free=RINGS.slice(0,4).flatMap(r=>Array.from({length:SPOKES},(_,i)=>webAt(r,i))).filter(p=>Math.abs(p.z)<6.3),taken=[];
 return names.map((name,i)=>{
  const row=Math.floor(i/6),col=row%2?5-i%6:i%6,want=vec((col-2.5)*3.85,0,(row-1.5)*3.5);
  const near=free.filter(p=>!taken.includes(p)).sort((a,b)=>a.distanceTo(want)-b.distanceTo(want));
  const gap=p=>Math.min(99,...taken.map(q=>q.distanceTo(p)));
  const at=near.find(p=>gap(p)>2.5)||near.find(p=>gap(p)>1.9)||want;
  taken.push(at);return [name,at]
 })
}
const specs=missionProjects.length>12?spread(missionProjects):(missionKey?missionProjects:layoutNodes.map(n=>n[0])).map((name,i)=>[name,webAt(RINGS[layoutNodes[i][1]],layoutNodes[i][2])]);
const points=specs.map(([name,at],id)=>{
 const btn=document.createElement('button'),label=document.createElement('span');btn.ariaLabel='Scan '+name;label.textContent=name;btn.append(label);$('nodes').append(btn);
 const p={name,id,at,btn,label,done:false,ok:false,hover:false};
 btn.onmouseenter=()=>p.hover=true;btn.onmouseleave=()=>p.hover=false;btn.onclick=()=>selectNode(p);return p
});
const lookup=p=>liveMode?[p.evidence?.version||'',p.evidence?.file||'NO_MATCH']:catalogue[p.name][target];
const count=()=>points.filter(p=>p.done).length;
const failed=()=>points.filter(p=>p.error).length;
const logs=$('log'),pad=n=>String(n).padStart(2,'0');
function log(tag,text,committedAt=null){
 const tail=logs.scrollHeight-logs.scrollTop-logs.clientHeight<22;
 const line=document.createElement('div');line.className='entry';
 const s=Math.floor(time*1000),stamp=pad(Math.floor(s/3600000))+':'+pad(Math.floor(s/60000)%60)+':'+pad(Math.floor(s/1000)%60);
 const worker=committedAt!==null;
 line.dataset.origin=worker?'worker':'patrol';
 const now=new Date(worker?committedAt*1000:Date.now()).toISOString();
 line.innerHTML='<time>'+(liveMode?now.slice(11,19):stamp)+'<span>.'+(liveMode?now.slice(20,23):String(s%1000).padStart(3,'0'))+'</span></time><b class="'+tag+'">'+tag+'</b><span></span>';
 line.firstChild.dateTime=now;line.firstChild.title=now;line.lastChild.textContent=text;logs.append(line);if(logs.children.length>240)logs.firstChild.remove();if(tail)logs.scrollTop=logs.scrollHeight;
 return line
}
function update(){
 const n=count(),m=points.filter(p=>p.done&&p.ok).length;
 $('scanned').textContent=n;$('total').textContent=' of '+points.length;$('matched').textContent=m;$('gaps').textContent=n-m;
 $('phase').textContent=paused?'Paused':({move:'Crawling',scan:'Scanning',result:'Checked',end:'Complete'})[mode];
 if(mode==='result'&&active.error&&!paused)$('phase').textContent='Failed';
 if(mode==='end'&&failed())$('phase').textContent=failed()+' failed';
 const done=mode==='end';document.body.classList.toggle('stopped',paused||done);
 const retry=done&&failed(),ready=retry?points.filter(canRetry).length:0;
 const endLabel=retry?(ready?'Retry '+ready:'Details'):liveMode?'Restart':'Replay';
 $('play').innerHTML=icon(paused||done?'play':'pause')+(done?endLabel:paused?'Resume':'Pause');
 $('play').title=retry?(ready?'Retry eligible failed checks':'Inspect a waiting or stopped check'):'';
 $('live').textContent=done?'Done':paused?'Paused':liveMode?'UTC':'Demo';
 if(missionKey)showFeedStatus();
 if(focus){
  const [v,file]=lookup(focus);
  $('pkg').textContent=focus.name+' '+v;
  $('detail').textContent=focus===active&&mode==='scan'?'Checking wheel tags…':focus.done?(focus.ok?'Matching wheel':'No matching wheel'):'Awaiting scan';
  $('detail').className=focus.done?(focus.ok?'match':'gap'):'waiting';
  $('file').textContent=focus.done?(focus.ok?file:'No matching file for '+targets[target]):targets[target];
  if(focus.error){
   $('detail').textContent='Check failed';$('detail').className='failed';$('file').textContent=focus.error
  }else if(focus.evidence){
   $('file').textContent+=' · '+focus.evidence.checked.replace('T',' ')+' · PyPI #'+focus.evidence.serial
  }
  if(watchMode){
   $('watchOne').hidden=false;
   $('watchOne').textContent=missionKey?'Ask Kestrel':'Watch';
   $('watchOne').href=missionKey
     ?'/missions/'+encodeURIComponent(missionKey)+'?ask=blockers#ask'
     :'/missions/new?project='+focus.name+'&target='+target;
   if(focus.done&&!focus.ok&&focus.evidence)$('detail').textContent=focus.evidence.reason;
  }
  $('source').hidden=liveMode&&!v;
  $('source').href='https://pypi.org/project/'+focus.name+'/'+v+'/#files';
  $('rescan').disabled=!!focus.error&&!canRetry(focus);
  $('rescan').textContent=focus.error?(focus.review?'Stopped':canRetry(focus)?'Retry':'Waiting'):focus.done?'Scan again':'Scan now';
 }
}
function route(p){
 if(pending){log('CANCEL','Leaving '+active.name+' · ignoring pending result');cancelScan()}
 active=p;mode='move';tick=0;origin=pos.clone();startYaw=heading;
 const delta=p.at.clone().sub(pos),angle=Math.atan2(delta.x,delta.z);
 turn=Math.atan2(Math.sin(angle-heading),Math.cos(angle-heading));
 dest=p.at.clone().addScaledVector(delta.normalize(),-2.13);
 duration=.52+Math.abs(turn)*.295+origin.distanceTo(dest)/2.05;
 log('MOVE','Kestrel → '+p.name);update()
}
function scan(){
 mode='scan';duration=2.15;tick=0;velocity=0;
 if(liveMode){
  active.done=false;active.error=null;active.evidence=null;
  log('SCAN','Requesting '+active.name+' · Ryvex worker');
  readNode(active)
 }else log('SCAN','Checking '+active.name+' '+lookup(active)[0]+' · wheel tags');
 sound(460);update()
}
function check(){
 if(pending){tick=duration;return}
 if(active.error){
  mode='result';duration=1.05;tick=0;update();return
 }
 const [v,file]=lookup(active);active.ok=file!=='NO_MATCH';active.done=true;
 mode='result';duration=1.05;tick=0;
 log(active.ok?'MATCH':'GAP',active.ok?file:active.name+' '+v+' · '+(active.evidence?.reason||'no matching wheel'));sound(active.ok?880:260,.22);update();
}
function next(){
 const p=points.find(p=>!p.done&&!p.error);
 if(p)return route(p);
 mode='end';log('DONE','Patrol complete · '+count()+' scanned · '+points.filter(p=>p.done&&!p.ok).length+' gap'+(points.filter(p=>p.done&&!p.ok).length===1?'':'s')+(failed()?' · '+failed()+' failed':''));update()
}
function advance(dt){
 time+=dt;tick+=dt;
 const t=clamp(tick/duration);
 if(mode==='move'){
   const split=(.42+Math.abs(turn)*.295)/duration;
   heading=startYaw+turn*smooth(clamp(t/split));
   const u=clamp((t-split)/(1-split)),d=origin.distanceTo(dest);
   const travel=u<.2?u*u*3.125:u>.8?1-(1-u)**2*3.125:(u-.1)*1.25;
   pos.lerpVectors(origin,dest,travel);
   velocity=d*Math.min(1.25,6.25*u,6.25*(1-u))/(duration*(1-split));
   if(t>=1)scan()
 }else if(mode==='scan'&&t>=1)check();
 else if(mode==='result'&&t>=1)next()
}
function closeCard(){focus=null;$('card').hidden=true}
function selectNode(p){
 focus=p;$('card').hidden=false;
 if(mode==='end'||paused||p.done||p.error){update();return}
 if(p!==active){log('QUEUE','Redirected to '+p.name);route(p)}else update();
 if(W<=700){closeCard();toast('Target · '+p.name)}
}
$('rescan').onclick=()=>{
 paused=false;
 if(focus===active&&pos.distanceTo(active.at)<2.1&&mode!=='move')scan();else route(focus);
 closeCard()
};
$('closeCard').onclick=closeCard;
function start(auto=true){
 clearTimeout(retryTimer);
 cancelScan();
 closeCard();target=$('target').value;$('targetName').textContent=targets[target];time=0;tick=0;velocity=0;paused=!auto;
 logs.replaceChildren();pos.set(-1.1,0,-.95);heading=1.01;for(const p of points){p.done=false;p.ok=false;p.error=null;p.evidence=null}
 if(watchMode&&!missionKey)$('saveWatch').href='/missions/new?project=numpy,pandas,duckdb,pyarrow&target='+target;
 if(liveMode)log('INIT','Kestrel · PyPI worker · UTC · 10 min cache');
 else log('INIT','Kestrel online · PyPI snapshot · 19 Dec 2026 UTC');
 log('QUEUE',points.length+' packages · '+targets[target]);
 const requested=missionKey&&new URLSearchParams(location.search).get('node');
 const first=points.find(p=>p.name===requested);
 if(first&&matchMedia('(min-width:701px)').matches){focus=first;$('card').hidden=false}
 route(first||points[0]);resetFeet();
}
$('target').onchange=()=>start(!paused);$('restart').onclick=()=>start();
$('speed').onchange=()=>{speed=Number($('speed').value);$('speedText').textContent=speed+'×';log('SYS','Motion speed · '+speed+'×')};
function toggle(){if(mode==='end')return failed()?retryPatrol():start();paused=!paused;log('SYS',paused?'Patrol paused':'Patrol resumed');update()}
$('play').onclick=toggle;
$('clear').onclick=()=>logs.replaceChildren();
$('copy').onclick=async()=>{
 const msg=[...logs.children].filter(l=>!missionKey||$('activityView').value==='all'||l.dataset.origin===$('activityView').value).map(l=>[...l.children].map(c=>c.textContent).join('  ')).join('\n');
 if(!msg)return toast('No activity yet');
 try{await navigator.clipboard.writeText(msg);toast('Activity copied')}catch{
 const a=document.createElement('textarea');a.value=msg;document.body.append(a);a.select();const ok=document.execCommand('copy');a.remove();toast(ok?'Activity copied':'Select the text to copy it')
 }};
$('collapse').onclick=()=>{const c=document.body.classList.toggle('closed');$('collapse').setAttribute('aria-expanded',!c);$('collapse').title=$('collapse').ariaLabel=(c?'Expand':'Collapse')+' activity';logs.scrollTop=logs.scrollHeight};
$('demo').onclick=$('help').onclick=()=>$('about').showModal();$('got').onclick=()=>$('about').close();
window.addEventListener('keydown',e=>{
 if($('about').open)return;
 if(e.key==='Escape')closeCard();
 if(e.target.tagName==='SELECT'||e.repeat)return;
 if(e.code==='Space'&&e.target.tagName!=='BUTTON'){e.preventDefault();toggle()}
 if(e.key.toLowerCase()==='r'&&!e.ctrlKey&&!e.metaKey)start()
});


if(liveMode)showLiveHelp();
