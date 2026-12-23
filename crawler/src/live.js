// Only the loopback worker serves a page with this flag. Files stay offline.
const liveMode=document.documentElement.dataset.worker==='local';
const watchMode=document.documentElement.dataset.watch==='1';
const missionKey=watchMode?document.documentElement.dataset.mission:null;
let pending=null;
function cancelScan(){
 if(pending)pending.abort();
 pending=null
}
// Retry timing is advisory. The worker always enforces the source limits.
let retryTimer;
function setRetryWakeup(){
 clearTimeout(retryTimer);
 const nextAt=Math.min(...points.filter(p=>p.error&&p.retryAt>performance.now()).map(p=>p.retryAt));
 if(Number.isFinite(nextAt)){
  retryTimer=setTimeout(()=>{update();setRetryWakeup()},Math.min(2147483647,Math.max(1,nextAt-performance.now()+1)));
 }
}
function canRetry(p){return p.error&&!p.review&&!(p.retryAt>performance.now())}
function retryPatrol(){
 const ready=points.filter(canRetry);
 if(!ready.length)return selectNode(points.find(p=>p.error&&!p.review)||points.find(p=>p.error));
 closeCard();
 for(const p of ready)p.error=null;
 log('QUEUE','Retrying '+ready.length+' failed check'+(ready.length===1?'':'s'));
 paused=false;
 route(ready[0])
}
async function readNode(node){
 node.review=false;
 node.retryAt=0;
 const request=new AbortController();
 pending=request;
 const timeout=setTimeout(()=>request.abort(),22000);
 const started=performance.now();
 try{
  const query=missionKey?'?'+new URLSearchParams({mission:missionKey,revision:document.documentElement.dataset.revision}):'';
  const response=await fetch('/api/scan/'+node.name+'/'+target+query,{
   method:'POST',headers:{'X-Kestrel':'scan'},signal:request.signal,cache:'no-store'
  });
  const data=await response.json().catch(()=>({}));
  if(request!==pending)return;
  if(!response.ok){
   if(watchMode&&(response.status===401||(missionKey&&[404,409].includes(response.status)))){
    paused=true;
    location.replace(response.status===401?'/login':response.status===404?'/missions':'/missions/'+encodeURIComponent(missionKey));
    return
   }
   const delay=Number(response.headers.get('Retry-After'));
   node.review=data.manual_review===true;
   if(Number.isFinite(delay)&&delay>0)node.retryAt=performance.now()+delay*1000;
   const hint=node.review?' · Needs manual review':data.retry_at?' · Retry after '+data.retry_at.replace('T',' '):'';
   throw new Error((data.error||'Worker HTTP '+response.status)+hint);
  }
  if(data.project!==node.name||data.target!==target||!['cache','200','304'].includes(data.source)||
     (!data.version&&data.status!=='unavailable')||!(data.file===null||typeof data.file==='string'))throw new Error('Unexpected worker response');
  node.evidence=data;
  const cached=data.source==='cache';
  const note=cached?'Checked '+data.checked.replace('T',' '):'PyPI HTTP '+data.source+' · '+Math.round(performance.now()-started)+' ms';
  log(cached?'CACHE':'FETCH',node.name+' '+(data.version||'outside range')+' · '+note+' · '+data.wheelCount+' wheels');
 }catch(err){
  if(request!==pending)return;
  node.error=request.signal.aborted?'Request timed out':err.message;
  node.evidence=null;
  log('ERROR',node.name+' · '+node.error);
  setRetryWakeup()
 }finally{
  clearTimeout(timeout);
  if(request===pending)pending=null
 }
}
function showLiveHelp(){
 document.body.classList.add('connected');
 $('demo').innerHTML='<i></i>PyPI worker';
 $('log').ariaLabel='Live worker session events in UTC';
 const lines=$('about').querySelectorAll('p');
 lines[0].textContent='This browser sends a check to your local Ryvex worker when Kestrel reaches a node. It reads public PyPI metadata for the highest stable version. It never downloads or runs a package.';
 lines[2].textContent='A solid blue mark means a matching wheel. A hollow mark means no match. A red mark means the check failed and is excluded from both totals. Click a node for the last observation and source. After a patrol, Retry checks only failed nodes that are ready. Details shows a waiting or stopped node. Use the circular arrow for a fresh patrol.';
 lines[3].textContent='UTC times follow the real clock. Speed controls animation only. CACHE reuses results for up to ten minutes. Pausing stops new checks, but a request in progress may finish. Closing the tab stops the patrol.';
 if(watchMode){
  lines[0].textContent='Each node requests public file metadata through the Ryvex worker. '+(missionKey?'This patrol uses the saved version rules.':'Each check selects the latest stable release.')+' No packages are downloaded or run.';
  lines[3].textContent='Times are in UTC. CACHE reuses checks for ten minutes. Pausing or closing this tab stops the visible patrol. Saved missions continue while the worker runs. Check the mission page for confirmed results.';
 }
 const a=document.createElement('a');a.href='/demo';a.textContent='Open offline snapshot demo ↗';a.style.marginLeft='12px';$('about').append(a)
}

// Saved missions have two clocks. Movement is local. The worker reports committed
// events with server timestamps, even once the visible patrol has finished.
let feedLabel='Linking';
function showFeedStatus(){
 const picker=$('activityView'), label=$('live');
 if(picker.value==='worker'||(picker.value==='all'&&mode==='end'))label.textContent=feedLabel;
 label.title='Worker stream · '+feedLabel;
 picker.title=label.title;
 picker.dataset.connected=feedLabel==='Linked'?'true':'false';
}
function connectMission(){
 const picker=$('activityView');
 const {revision,cursor:initial}=document.documentElement.dataset;
 let source=null, cursor=Number(initial), timer=null, polling=null;
 const base='/v1/missions/'+encodeURIComponent(missionKey);
 const position=()=>'?revision='+revision+'&after='+cursor;
 if(!revision||!Number.isSafeInteger(cursor))return;
 picker.hidden=false;
 picker.parentElement.querySelector('h2').hidden=true;
 const about=$('about').querySelectorAll('p');
 about[3].textContent+=' Worker rows use the saved mission’s UTC event times. The stream starts when you open this tab. Filter the activity to see only worker events or only this patrol. Clearing activity affects this display only. Polling checks for worker events every 30 seconds when streaming is unavailable.';
 picker.onchange=()=>{
  logs.dataset.view=picker.value;
  logs.scrollTop=logs.scrollHeight;
  update();
 };
 function status(value){feedLabel=value;showFeedStatus()}
 function stop(){
  source?.close();source=null;
  clearTimeout(timer);timer=null;
  polling?.abort();polling=null;
  status('Offline');
 }
 function reset(){
  stop();cancelScan();paused=true;
  location.replace('/missions/'+encodeURIComponent(missionKey));
 }
 function append(row){
  if(!Number.isSafeInteger(row.id)||row.id<=cursor||!Number.isFinite(row.at))return;
  cursor=row.id;
  const line=log('WORKER',row.kind.toUpperCase()+' · '+row.message,row.at);
  line.dataset.kind=row.kind;line.dataset.eventId=String(row.id);
  if(row.kind==='pause'||row.kind==='archive')reset();
 }
 function schedule(delay){
  clearTimeout(timer);
  timer=setTimeout(()=>{timer=null;poll()},delay);
 }
 async function poll(){
  if(document.hidden||source||polling)return;
  const request=polling=new AbortController();
  const timeout=setTimeout(()=>request.abort(),12000);
  let delay=30000;
  try{
   const res=await fetch(base+'/activity'+position(),{signal:request.signal,cache:'no-store'});
   if(request!==polling)return;
   if([401,404,409].includes(res.status)){reset();return}
   if(!res.ok){
    delay=Math.max(delay,Number(res.headers.get('Retry-After'))*1000||0);
    throw new Error();
   }
   const batch=await res.json();
   if(request!==polling)return;
   status('Polling');
   for(const row of batch.events){
    append(row);
    if(request!==polling)return;
   }
   if(batch.more)delay=2000;
  }catch{
   if(request===polling)status('Retrying');
  }finally{
   clearTimeout(timeout);
   if(request===polling){
    polling=null;
    schedule(Math.min(delay,2147483647));
   }
  }
 }
 function listen(){
  if(document.hidden||source||polling||timer)return;
  status('Linking');
  if(!window.EventSource){poll();return}
  const url=base+'/events'+position();
  const current=source=new EventSource(url);
  current.onopen=()=>{if(current===source)status('Linked')};
  current.onerror=()=>{
   if(current!==source)return;
   if(current.readyState===EventSource.CLOSED){
    current.close();source=null;
    status('Retrying');schedule(15000);
   }
   else status('Retrying');
  };
  current.addEventListener('reset',()=>{if(current===source)reset()});
  current.onmessage=event=>{
   if(current===source)append(JSON.parse(event.data));
  };
 }
 document.addEventListener('visibilitychange',()=>document.hidden?stop():listen());
 window.addEventListener('pagehide',stop);
 window.addEventListener('pageshow',listen);
 listen();
}
