let W,H,D,scale,zoom=1,az=0,elev=1.215,fit=false,resizeNeeded=true;
const look=vec(),focusCam=vec();
let seed=71;
function random(){seed=(Math.imul(1664525,seed)+1013904223)>>>0;return seed/4294967296}
const specks=Array.from({length:1500},()=>[vec(54*random()-27,random()*3-2,46*random()-23),random()]);
const strands=[],anchors=points.map(p=>p.at);
for(let z=-20;z<=20;z+=2.8)for(let x=-24;x<=24;x+=3.3){
 let p=vec(x+random()*2,-.2-random()*.45,z+random()*1.7);
 if(!anchors.some(a=>a.distanceTo(p)<1.42))anchors.push(p)
}
for(let i=0;i<anchors.length;i++){
 const a=anchors[i];
 const near=anchors.map((p,id)=>[p.distanceTo(a),id]).sort((a,b)=>a[0]-b[0]);
 for(let [len,j] of near.slice(1,6))if(i<j&&len<5.6)strands.push([a,anchors[j],random(),i<points.length])
}
for(let i=0;i<points.length;i++){
 const near=points.filter(p=>p.id!==i).sort((a,b)=>a.at.distanceTo(points[i].at)-b.at.distanceTo(points[i].at));
 for(const p of near.slice(0,3))if(!strands.some(([a,b])=>a===points[i].at&&b===p.at||b===points[i].at&&a===p.at))strands.push([points[i].at,p.at,random(),true]);
}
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
function halo(ctx,p,r,col,v){
 const g=ctx.createRadialGradient(p.x,p.y,0,p.x,p.y,r);
 g.addColorStop(0,col);g.addColorStop(.25,col+'66');g.addColorStop(1,col+'00');ctx.globalAlpha=v;dot(ctx,p,r,g);ctx.globalAlpha=1
}
function wirefield(){
 const c=field;c.clearRect(0,0,W,H);front.clearRect(0,0,W,H);
 for(const [p,size] of specks){const a=screen(p);if(inside(a))dot(c,a,.27+size*.65,'rgba(147,201,202,'+(.1+.38*size)+')')}
 const mapped=new Map(anchors.map(p=>[p,screen(p)]));
 for(const [a,b,q,strong] of strands){
  const l=mapped.get(a),r=mapped.get(b);
  if(!inside(l,300)&&!inside(r,300))continue;
  const x=(l.x+r.x)*.5,y=(l.y+r.y)*.5+Math.min(scale*.3,20)*q;
  c.beginPath();c.moveTo(l.x,l.y);c.quadraticCurveTo(x,y,r.x,r.y);c.strokeStyle=strong?'rgba(117,170,179,'+(.28+q*.18)+')':'rgba(112,161,174,'+(.155+q*.14)+')';c.lineWidth=strong?.9:.75;c.stroke();
  if(q<.3)dot(c,{x,y:y-q*scale*.1},1,'#5b8286')
 }
 for(const a of anchors.slice(points.length)){
   const p=mapped.get(a);if(!inside(p))continue;
   halo(c,p,9,'#7296aa',.32);dot(c,p,1.6,'#688494')
 }
 const mid=screen(pos);halo(c,mid,2.6*scale,'#34eab9',.07);
 for(const trail of shadows){
   const ps=trail.map(v=>screen(vec(v.x-.09*v.y,0,v.z+.27*v.y)));
   for(let i=1;i<ps.length;i++)line(c,ps[i-1],ps[i],'#00000068',Math.max(1,scale*.06))
 }
 halo(c,mid,scale*1.4,'#000000',.9);
 if(mode==='move'||mode==='scan'){
  const end=screen(active.at),start=screen(pos.clone().addScaledVector(forward(),.82).add(vec(0,.65,0)));
  c.setLineDash([4,6]);c.lineDashOffset=-time*20;
  line(c,start,end,mint+'ad',1.3);c.setLineDash([]);
  if(mode==='scan'){
    const t=tick/duration,y=Math.sin(elev),r=scale*.85;
    const grad=c.createLinearGradient(start.x,start.y,end.x,end.y);grad.addColorStop(0,'#55ffd65e');grad.addColorStop(1,'#64ffd404');
    const a=Math.atan2(end.y-start.y,end.x-start.x),da=Math.PI*.105;
    c.beginPath();c.moveTo(start.x,start.y);c.arc(start.x,start.y,Math.hypot(start.x-end.x,start.y-end.y)+.4*r,a-da,a+da);c.closePath();c.fillStyle=grad;c.fill();
    for(let k=0;k<2;k++){
     const f=(t*2+k*.5)%1;c.globalAlpha=(1-f)*.75;ring(c,end,12+r*f,mint,1,y)
    }c.globalAlpha=1;
    line(c,end,{x:end.x+r*.72*Math.sin(2*TAU*t),y:end.y-r*y*.72*Math.cos(2*TAU*t)},mint+'c0',1.4)
  }
 }
}
function nodes(){
 const c=field,compact=W<=700,short=H<330,used=[];
 for(const p of [...points].sort((a,b)=>Number(b===active)-Number(a===active))){
   const pt=screen(p.at),on=p===active&&mode!=='end',hot=on||p.hover||focus===p;
   const ink=on&&mode!=='result'?mint:p.error?'#ff8585':p.done?(p.ok?mint:amber):hot?mint:ice;
   const r=(fit&&compact?4:hot?10:7)*clamp(scale/55,.74,1.1), btn=p.btn;
   if(!inside(pt,8)){btn.hidden=true;btn.style.display='none';continue}
   btn.hidden=false;btn.style.display='flex';btn.style.left=pt.x+'px';btn.style.top=pt.y+'px';
   const topSafe=short?90:compact?119:105;
   const blocked=(pt.y<topSafe&&(compact||pt.x<310||pt.x>W-290))||pt.y>H-(short?58:80);
   btn.style.pointerEvents=blocked?'none':'auto';btn.tabIndex=blocked?-1:0;
   c.globalAlpha=blocked?.4:1;
   halo(c,pt,r*(hot?6:4.2),ink,blocked?.13:hot?.58:p.done?.48:.33);
   c.globalAlpha=blocked?.35:1;
   ring(c,pt,r+4,ink+(hot?'99':'44'),1);
   dot(c,pt,r*.92,'#0a171c');ring(c,pt,r,ink,1.2);
   dot(c,pt,r*.51,ink);dot(c,{x:pt.x-1,y:pt.y-1},r*.23,'#edffff');
   if(hot){
     ring(c,pt,r+9,ink+'7a',1);
     for(let i=0;i<4;i++)ring(c,pt,r+12,ink,1.6,1,.36,i*Math.PI*.5-.18)
   }
   if(on&&mode==='scan')ring(c,pt,r+14,mint,2.5,1,TAU*clamp(tick/duration));
   if(on&&mode==='result'){c.globalAlpha=1-tick/duration;ring(c,pt,r+16+scale*tick,ink,1.2,Math.sin(elev))}
   c.globalAlpha=1;
   const labelWidth=p.name.length*(compact?7:8)+14;
   const dx=clamp(pt.x,labelWidth/2+4,W-labelWidth/2-4)-pt.x;
   const center=screen(pos.clone().add(vec(0,.7,0)));
   const above=pt.y<center.y-16&&pt.y>topSafe+28;
   const dy=above?(hot?-48:-36):(hot?31:19);
   const overBody=Math.hypot(center.x-pt.x-dx,center.y-pt.y-dy-9)<scale*1.02+labelWidth*.4;
   const hide=blocked||(!hot&&overBody)||used.some(([x,y,w])=>Math.abs(x-pt.x-dx)<(w+labelWidth)/2&&Math.abs(y-pt.y-dy)<20);
   p.label.hidden=hide;p.label.style.top=20+dy+'px';p.label.style.transform='translateX('+dx+'px)';p.label.style.color=p.error||p.done||hot?ink:'';
   if(!hide)used.push([pt.x+dx,pt.y+dy,labelWidth])
 }
}
function overlay(){
 for(const [p,r,c,o] of lights){
  const pt=screen(p);halo(front,pt,Math.max(3,r*scale),c,o);
  if(o>=.7)dot(front,pt,Math.max(1,.021*scale),c)
 }
 const tl=front.createLinearGradient(0,0,0,H);
 tl.addColorStop(0,'#060a0de0');tl.addColorStop(.17,'#060a0d00');tl.addColorStop(.8,'#060a0d00');tl.addColorStop(1,'#060a0dee');
 front.fillStyle=tl;front.fillRect(0,0,W,H);
}

