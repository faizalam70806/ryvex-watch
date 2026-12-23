let W,H,D,scale,zoom=1,az=0,elev=1.215,fit=false,resizeNeeded=true;
const look=vec(),focusCam=vec();
// The ground is the website's web: a thread every 15 degrees and rings that sag towards the middle.
const threads=Array.from({length:SPOKES},(_,i)=>[webAt(.55,i),webAt(RINGS.at(-1),i)]);
const hoops=RINGS.map(r=>Array.from({length:SPOKES},(_,i)=>[webAt(r,i),webAt(r*.9,i+.5),webAt(r,i+1)]));
function resize(){
 W=stage.clientWidth;H=stage.clientHeight;D=Math.min(devicePixelRatio||1,2);
 for(const ctx of [field,front,soft])if(ctx){
   ctx.canvas.width=W*D;ctx.canvas.height=H*D;ctx.setTransform(D,0,0,D,0,0)
 }
 if(renderer){renderer.setPixelRatio(D);renderer.setSize(W,H,false)}
 logs.scrollTop=logs.scrollHeight;resizeNeeded=false
}
const screen=p=>{const pt=p.clone().project(cam);return {x:W*(pt.x+1)*.5,y:H*(1-pt.y)*.5,z:pt.z}};
const inside=(p,m=5)=>p.x>-m&&p.x<W+m&&p.y>-m&&p.y<H+m;
function camera(){
 const compact=W<=700,short=H<330;
 scale=fit?Math.min((W-100)/(points.length>12?22:19),(H-(compact?220:186))/(points.length>12?13:11.3)):Math.min(W/(compact?8.6:13.9),H/(short?6.95:7.85))*zoom;
 scale=Math.max(6,scale);
 look.copy(pos);
 look.x-=(compact?.34:1.92)*Math.tanh(pos.x/4.8);
 look.z-=(compact?.45:.84)*Math.tanh(pos.z/3.3);
 look.addScaledVector(forward(),compact?.58:.34);
 look.y=.25;
 if(fit)look.set(.8,0,.1);
 focusCam.copy(look);
 cam.position.set(Math.sin(az)*Math.cos(elev)*46,Math.sin(elev)*46,Math.cos(az)*Math.cos(elev)*46).add(focusCam);
 cam.lookAt(focusCam);
 const off=compact?24:9;
 cam.left=-W/(scale*2);cam.right=-cam.left;cam.top=(H/2+off)/scale;cam.bottom=(-H/2+off)/scale;
 cam.updateProjectionMatrix();cam.updateMatrixWorld()
}
function line(ctx,a,b,color,width=1){ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke()}
function dot(ctx,p,r,c){ctx.beginPath();ctx.arc(p.x,p.y,Math.max(.25,r),0,TAU);ctx.fillStyle=c;ctx.fill()}
function ring(ctx,p,r,c,w=1,aspect=1,end=TAU,start=-Math.PI/2){
 ctx.beginPath();ctx.ellipse(p.x,p.y,r,r*aspect,0,start,start+end);ctx.lineWidth=w;ctx.strokeStyle=c;ctx.stroke()
}
function mark(ctx,p,r,state){
 // Blue means a wheel exists. Hollow means none. Dotted means not checked yet.
 dot(ctx,p,r,state==='match'?blue:sun);
 if(state==='match')return;
 ctx.setLineDash(state==='waiting'?[r*.42,r*.42]:[]);ring(ctx,p,r,state==='error'?red:ink,Math.max(2,r*.24));ctx.setLineDash([]);
 if(state==='error')for(const s of [-1,1])line(ctx,{x:p.x-r*.36,y:p.y-r*.36*s},{x:p.x+r*.36,y:p.y+r*.36*s},red,Math.max(2,r*.22))
}
function wirefield(){
 const c=field;c.clearRect(0,0,W,H);front.clearRect(0,0,W,H);
 c.lineCap='round';c.strokeStyle=ink;c.lineWidth=clamp(scale*.028,1,2);
 c.globalAlpha=.42;c.beginPath();
 for(const [a,b] of threads){const p=screen(a),q=screen(b);c.moveTo(p.x,p.y);c.lineTo(q.x,q.y)}
 c.stroke();c.globalAlpha=.3;c.beginPath();
 for(const hoop of hoops)for(const [i,[a,m,b]] of hoop.entries()){
  const p=screen(a),k=screen(m),q=screen(b);if(!i)c.moveTo(p.x,p.y);
   c.quadraticCurveTo(k.x,k.y,q.x,q.y)
 }
 c.stroke();c.globalAlpha=1;
 // Thin the web out behind the title. Kestrel is drawn later and stays solid.
 const shade=c.createLinearGradient(0,0,0,Math.min(150,H*.3));
 shade.addColorStop(0,sun);shade.addColorStop(1,sun+'00');c.fillStyle=shade;c.fillRect(0,0,W,H);
 if(mode==='move'||mode==='scan'){
  const end=screen(active.at),start=screen(pos.clone().addScaledVector(forward(),.8).add(vec(0,.6,0)));
  if(mode==='scan'){
    const t=tick/duration,y=Math.sin(elev),r=scale*.8,reach=Math.hypot(start.x-end.x,start.y-end.y)+r*.5;
    const a=Math.atan2(end.y-start.y,end.x-start.x),spread=Math.PI*.12;
    const beam=c.createLinearGradient(start.x,start.y,end.x,end.y);beam.addColorStop(0,'#ffffffe6');beam.addColorStop(1,'#ffffff59');
    c.beginPath();c.moveTo(start.x,start.y);c.arc(start.x,start.y,reach,a-spread,a+spread);c.closePath();c.fillStyle=beam;c.fill();
    for(let k=0;k<2;k++){const f=(t*2+k*.5)%1;c.globalAlpha=1-f;ring(c,end,14+r*f,'#ffffff',3,y)}
    c.globalAlpha=1
  }else{
    c.setLineDash([2,11]);c.lineDashOffset=-time*26;line(c,start,end,ink,4);c.setLineDash([])
  }
 }
 // A flat shadow, offset away from the light.
 const fall=v=>screen(vec(v.x+.2*v.y,0,v.z+.34*v.y));
 c.globalAlpha=.17;c.lineJoin='round';c.strokeStyle=c.fillStyle=ink;c.beginPath();
 for(const leg of shadows)leg.forEach((v,i)=>{const p=fall(v);i?c.lineTo(p.x,p.y):c.moveTo(p.x,p.y)});
 c.lineWidth=scale*.17;c.stroke();
 if(shadows.body){c.beginPath();shadows.body.forEach((v,i)=>{const p=fall(v);i?c.lineTo(p.x,p.y):c.moveTo(p.x,p.y)});c.closePath();c.fill()}
 c.globalAlpha=1
}
function nodes(){
 const c=field,compact=W<=700,short=H<330,side=Math.max(24,(W-1240)/2),used=[];
 for(const p of [...points].sort((a,b)=>Number(b===active)-Number(a===active))){
   const pt=screen(p.at),on=p===active&&mode!=='end',hot=on||p.hover||focus===p,btn=p.btn;
   const state=p.error?'error':p.done?(p.ok?'match':'gap'):'waiting';
   const r=(fit&&compact?6:hot?14:10.5)*clamp(scale/55,.72,1.15);
   if(!inside(pt,8)){btn.hidden=true;btn.style.display='none';continue}
   btn.hidden=false;btn.style.display='flex';btn.style.left=pt.x+'px';btn.style.top=pt.y+'px';
   const topSafe=short?90:compact?142:118;
   const blocked=(pt.y<topSafe&&(compact||pt.x<side+410||pt.x>W-side-470))||pt.y>H-(short?58:86);
   btn.style.pointerEvents=blocked?'none':'auto';btn.tabIndex=blocked?-1:0;
   // Never peek out from behind the title. Under the lower controls a faint mark is enough.
   if(blocked&&pt.y<topSafe){p.label.hidden=true;btn.classList.remove('hot');continue}
   c.globalAlpha=blocked?.3:1;
   mark(c,pt,r,state);
   if(hot)ring(c,pt,r+7,ink,2);
   if(on&&mode==='scan'){ring(c,pt,r+7,'#ffffff',6);ring(c,pt,r+7,ink,6,1,TAU*clamp(tick/duration))}
   if(on&&mode==='result'){const t=tick/duration;c.globalAlpha=1-t;ring(c,pt,r+8+scale*t,p.ok?blue:p.error?red:ink,4,Math.sin(elev))}
   c.globalAlpha=1;
   const labelWidth=p.name.length*(compact?7.4:8.6)+18;
   const dx=clamp(pt.x,labelWidth/2+4,W-labelWidth/2-4)-pt.x;
   const center=screen(pos.clone().add(vec(0,.7,0)));
   const above=pt.y<center.y-16&&pt.y>topSafe+28;
   const dy=above?(hot?-54:-43):(hot?27:19);
   const overBody=Math.hypot(center.x-pt.x-dx,center.y-pt.y-dy-9)<scale*1.02+labelWidth*.4;
   const hide=blocked||(!hot&&overBody)||used.some(([x,y,w])=>Math.abs(x-pt.x-dx)<(w+labelWidth)/2&&Math.abs(y-pt.y-dy)<25);
   p.label.hidden=hide;p.label.style.top=20+dy+'px';p.label.style.transform='translateX('+dx+'px)';btn.classList.toggle('hot',hot);
   if(!hide)used.push([pt.x+dx,pt.y+dy,labelWidth])
 }
}
