function resetView(all=false){
 zoom=1;az=0;elev=all?1.35:1.215;fit=all;
 $('fit').classList.toggle('on',fit);$('fit').ariaPressed=String(fit)
}
function adjustZoom(k){
 if(fit)resetView();
 zoom=clamp(zoom*k,.6,1.78);
}
$('fit').onclick=()=>resetView(!fit);$('home').onclick=()=>resetView();
$('in').onclick=()=>adjustZoom(1.18);$('out').onclick=()=>adjustZoom(1/1.18);
stage.addEventListener('wheel',e=>{e.preventDefault();adjustZoom(Math.exp(-clamp(e.deltaY,-160,160)*.0015))},{passive:false});
const fingers=new Map();
function span(){const [a,b]=[...fingers.values()];return Math.hypot(a.x-b.x,a.y-b.y)}
stage.onpointerdown=e=>{
 if(e.target.closest('button'))return;
 stage.setPointerCapture(e.pointerId);fingers.set(e.pointerId,{x:e.clientX,y:e.clientY});
};
stage.onpointermove=e=>{
 const p=fingers.get(e.pointerId);if(!p)return;
 const dx=e.clientX-p.x,dy=e.clientY-p.y,pinch=fingers.size===2,old=pinch?span():0;
 p.x=e.clientX;p.y=e.clientY;
 if(pinch){if(old>0)adjustZoom(span()/old);return}
 if(fit)resetView();
 az-=dx*.007;elev=clamp(elev+dy*.006,.35,1.51)
};
stage.onlostpointercapture=stage.onpointercancel=stage.onpointerup=e=>fingers.delete(e.pointerId);
new ResizeObserver(()=>resizeNeeded=true).observe(stage);
let last=0,dirty=true;
// Stop issuing draw calls while paused or complete, but keep camera controls responsive.
for(const event of ['click','wheel','pointermove','pointerleave','change','keydown','focusin'])
 window.addEventListener(event,()=>dirty=true,{capture:true,passive:true});
function frame(ms){
 if(resizeNeeded||D!==Math.min(devicePixelRatio||1,2)){resize();dirty=true}
 let dt=Math.min((ms-last)/1000,.15)*speed;last=ms;
 const running=!paused&&!$('about').open&&!document.hidden&&mode!=='end';
 if(!running&&!dirty){requestAnimationFrame(frame);return}
 dirty=false;
 if(running){
  while(dt>0&&mode!=='end'){let part=Math.min(dt,1/90);advance(part);gait(part);dt-=part}
 }
 camera();wirefield();nodes();drawSpider();overlay();
 requestAnimationFrame(frame)
}
start(!reduced);
if(missionKey)connectMission();
requestAnimationFrame(frame);
