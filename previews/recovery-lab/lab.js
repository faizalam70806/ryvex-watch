const liveMode=true,watchMode=false,missionKey='lab';
const records=/*records*/;
/*retry*/
let advanced=false;
const emitted=new Set();
function resetLab(){
 advanced=false;
 emitted.clear();
 for(const node of points){node.retryAt=0;node.review=false}
}
function readNode(node){
 const rows=records[node.name],record=rows[advanced?rows.length-1:0];
 for(const event of record.events){
  if(emitted.has(event.id))continue;
  emitted.add(event.id);
  const line=log('WORKER',event.kind.toUpperCase()+' · '+event.message,event.at);
  line.dataset.eventId=String(event.id);
  line.dataset.kind=event.kind;
 }
 node.error=record.error;
 node.retryAt=record.error?Infinity:0;
 node.evidence=record.observed&&{...record.observed,checked:new Date(record.observed.checked*1000).toISOString()};
 if(node.error){
  log('ERROR',node.name+' · '+node.error+' · '+record.wait+'s hold');
 }else log('CACHE',node.name+' '+node.evidence.version+' · sample file');
}
function showFeedStatus(){
 const blocked=points.find(n=>n.error),end=mode==='end',button=$('skip');
 const phase=blocked?2:end?3:advanced?2:1;
 const wait=records.pyarrow[0].wait;
 $('step').textContent='0'+phase+' / 03   '+['SCAN','RETRY','REVIEW'][phase-1];
 $('guide').dataset.state=phase===2?'retry':'other';
 let hint=paused?'Press Resume to continue the offline exercise.':'Follow Kestrel through four sample packages. Watch for a simulated rate limit.';
 if(blocked&&!advanced)hint='PyArrow hit a simulated rate limit. It stays out of the gap count.';
 if(blocked&&advanced)hint=end?'Choose Retry 1 to revisit PyArrow. Your successful checks stay in place.':'Finish the patrol, then retry PyArrow.';
 if(!blocked&&advanced)hint='Kestrel is checking the PyArrow sample again.';
 if(end&&!blocked)hint='The PyArrow sample has an x64 wheel. This ARM64 target needs a different file.';
 if(paused&&phase===2)hint='Resume the patrol to finish checking the sample.';
 $('instruction').textContent=hint;
 button.hidden=!end||!!(blocked&&advanced);
 button.textContent=blocked?'Skip '+wait+' s':'Inspect gap';
 button.onclick=()=>{
  if(!blocked)return selectNode(points.find(p=>p.name==='pyarrow'));
  advanced=true;
  blocked.retryAt=0;
  closeCard();
  log('SYS','Skipped '+wait+' simulated seconds · retry available');
  update();
 };
 $('live').textContent='Demo';
}
function showLiveHelp(){
 $('log').ariaLabel='Offline demonstration events';
 const lines=$('about').querySelectorAll('p');
 lines[0].textContent='Offline exercise using four individual wheel filenames from the 19 December 2026 sample. Worker events come from a simulated run of Ryvex. It makes no network requests.';
 lines[2].textContent='Mint means a matching sample file. Red is a failed check. Choose Skip 60 s, then Retry 1. Amber marks a missing match in this sample. Check current PyPI files separately.';
 lines[3].textContent='The terminal clock shows elapsed playback time including the simulated skip. Replay starts over. No results are saved.';
}
function connectMission(){
 const picker=$('activityView');
 picker.hidden=false;
 picker.parentElement.querySelector('h2').hidden=true;
 picker.onchange=()=>{
  logs.dataset.view=picker.value;
  logs.scrollTop=logs.scrollHeight;
  update();
 };
}
