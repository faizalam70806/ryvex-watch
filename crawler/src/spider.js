// Kestrel as a block with jointed legs, the same figure the website draws at the centre of its web.
// Flat tones and one draw call. No textures, no lights.
const world=new THREE.Scene(),cam=new THREE.OrthographicCamera(-1,1,1,-1,.1,180);
const stage=$('scene'),field=$('grid').getContext('2d'),front=$('fx').getContext('2d');
let renderer=null,soft=null;
try{
 const opts={antialias:true,alpha:true,powerPreference:'low-power'};
 const context=$('gl').getContext('webgl2',opts)||$('gl').getContext('webgl',opts);
 if(context)renderer=new THREE.WebGLRenderer({...opts,canvas:$('gl'),context});
}catch(e){console.warn('Using projected geometry',e)}
if(!renderer)soft=$('gl').getContext('2d')||front;
const faces=[],shadows=[];
const upload=(()=>{
 const g=new THREE.BufferGeometry(),max=16000,buf=new Float32Array(max*3),rgb=new Float32Array(max*3);
 for(const [name,v] of [['position',buf],['color',rgb]])g.setAttribute(name,new THREE.BufferAttribute(v,3).setUsage(THREE.DynamicDrawUsage));
 const mesh=new THREE.Mesh(g,new THREE.MeshBasicMaterial({vertexColors:true,side:THREE.DoubleSide}));
 mesh.frustumCulled=false;world.add(mesh);
 return ()=>{
  let i=0;for(const [c,...corners] of faces)for(const p of corners){buf[i]=p.x;rgb[i++]=(c>>16)/255;buf[i]=p.y;rgb[i++]=((c>>8)&255)/255;buf[i]=p.z;rgb[i++]=(c&255)/255}
  g.setDrawRange(0,i/3);g.attributes.position.needsUpdate=g.attributes.color.needsUpdate=true;
 }
})();
// Three flat tones each: facing the light, turned away, underneath.
const BLUE=[0x2b5eea,0x1f4fd8,0x163a9f],INK=[0x1b2658,0x111a44,0x0a102e],SUN=[0xffd24f,0xffc629,0xdc9c00];
const sunward=vec(-.36,.86,.36).normalize(),sideVec=vec(1,0,0),up=vec(0,1,0);
const tone=(set,n)=>{const d=n.dot(sunward);return set[d>.5?0:d>-.05?1:2]};
const tri=(a,b,c,col)=>faces.push([col,a,b,c]);
function strut(a,b,r,r2,set){
 const axis=b.clone().sub(a).normalize(),u=vec().crossVectors(axis,Math.abs(axis.y)>.95?sideVec:up).normalize(),v=vec().crossVectors(u,axis);
 const around=i=>u.clone().multiplyScalar(Math.cos(i*TAU/8)).addScaledVector(v,Math.sin(i*TAU/8));
 const rim=(p,w)=>Array.from({length:8},(_,i)=>p.clone().addScaledVector(around(i),w));
 const m=rim(a,r),n=rim(b,r2);
 for(let i=0;i<8;i++){const j=(i+1)%8,col=tone(set,around(i+.5));tri(m[i],m[j],n[i],col);tri(n[i],n[j],m[j],col)}
}
// A unit ball with shared corners. The light never moves, so its tones are fixed.
const ball=(()=>{
 const at=new THREE.IcosahedronGeometry(1,soft?1:2).attributes.position,corners=[],ids=new Map(),sides=[];
 for(let i=0;i<at.count;i+=3)sides.push([0,1,2].map(k=>{
  const p=vec(at.getX(i+k),at.getY(i+k),at.getZ(i+k)),key=[p.x,p.y,p.z].map(n=>Math.round(n*1e3)).join();
  if(!ids.has(key)){ids.set(key,corners.length);corners.push(p)}
  return ids.get(key)
 }));
 const facing=sides.map(s=>s.reduce((n,k)=>n.add(corners[k]),vec()).normalize());
 return {corners,sides,facing}
})();
function joint(c,r,set,squash=1){
 const moved=ball.corners.map(p=>vec(c.x+p.x*r,c.y+p.y*r*squash,c.z+p.z*r));
 ball.sides.forEach(([a,b,d],i)=>tri(moved[a],moved[b],moved[d],tone(set,ball.facing[i])))
}
// The body's outline: a rounded rectangle, pulled in by `inset`.
function slab(inset){
 const w=.41-inset,l=.74-inset,r=Math.max(.02,.15-inset),out=[];
 for(const [x,z,from] of [[1,1,0],[-1,1,1],[-1,-1,2],[1,-1,3]])for(let i=0;i<4;i++){
  const a=(from+i/3)*Math.PI/2;out.push([x*(w-r)+r*Math.cos(a),z*(l-r)+r*Math.sin(a)])
 }
 return out
}
const outline=slab(0),lip=slab(.035),rim=slab(.115),plate=slab(.13);
const legs=[];
for(const sign of [-1,1])for(let i=0;i<4;i++){
 const [x,z]=[[1.26,2.02],[2.27,.76],[2.2,-.76],[1.27,-2.03]][i];
 legs.push({sign,i,foot:vec(),rest:vec(sign*x,0,z),phase:(i+(sign===1?1:0))%2,step:0})
}
function local(x,y,z,yaw=heading){const s=Math.sin(yaw),c=Math.cos(yaw);return vec(x*c+z*s+pos.x,y,x*-s+z*c+pos.z)}
function rest(l,yaw=heading){return local(l.rest.x,0,l.rest.z,yaw)}
function resetFeet(){for(const l of legs){l.foot=rest(l);l.step=0}cycle=0}
function gait(dt){
 const angular=mode==='move'&&tick<.42+Math.abs(turn)*.295;
 const rate=angular?3.6:1.2+velocity*.45;
 cycle+=dt*rate;
 for(const l of legs){
  const slot=(cycle+.5*l.phase+.04*l.i)%1;
  if(!l.step&&slot<.44&&l.foot.distanceTo(rest(l))>.16){
    l.from=l.foot.clone();
    const future=angular?startYaw+turn*smooth(clamp((tick+.16)/(.42+Math.abs(turn)*.295))):heading;
    l.to=rest(l,future).addScaledVector(forward(),Math.min(velocity*.23,pos.distanceTo(dest)));
    l.step=.001;l.period=.43/rate
  }
  if(l.step){
   l.step=Math.min(1,l.step+dt/l.period);
   l.foot.lerpVectors(l.from,l.to,smooth(l.step));l.foot.y=.29*Math.sin(Math.PI*l.step);
   if(l.step>=1){l.step=0;l.foot.y=0}
  }
 }
}
function drawSpider(){
 faces.length=shadows.length=0;
 const pulse=mode==='scan'?Math.sin(Math.PI*tick/duration):0;
 const base=.62+.032*Math.sin(cycle*TAU*2)*velocity*.45-.12*pulse;
 const body=(x,y,z)=>local(x,base+y-z*.04,z);
 for(const l of legs){
  const {i,sign:s}=l,hip=body(.36*s,.03,[.56,.21,-.19,-.55][i]),foot=l.foot.clone();foot.y+=.12;
  const rad=foot.clone().sub(hip),d=rad.length();rad.normalize();
  // Knees rise and lean towards the head, so the joints read from above as they do on the website.
  const lean=forward();lean.addScaledVector(rad,-lean.dot(rad)).normalize();
  const bend=up.clone().addScaledVector(rad,-rad.y).normalize().multiplyScalar(.76).addScaledVector(lean,.65).normalize();
  const thigh=1.24,shin=1.5,along=clamp((d*d+thigh*thigh-shin*shin)/(2*d),0,thigh);
  const knee=hip.clone().addScaledVector(rad,along).addScaledVector(bend,Math.sqrt(Math.max(0,thigh*thigh-along*along)));
  strut(hip,knee,.095,.09,BLUE);strut(knee,foot,.09,.075,BLUE);
  joint(knee,.165,INK);joint(foot,.15,INK);
  shadows.push([hip,knee,foot])
 }
 // Blue sides and rim around a sunken ink plate, then the eye.
 const layer=(shape,y)=>shape.map(([x,z])=>body(x,y,z)),middle=body(0,0,0);
 const band=(a,b,set)=>{for(let i=0;i<a.length;i++){
  const j=(i+1)%a.length,n=vec().crossVectors(a[j].clone().sub(a[i]),b[i].clone().sub(a[i])).normalize();
  if(n.dot(a[i].clone().sub(middle))<0)n.negate();
  const col=tone(set,n);tri(a[i],a[j],b[i],col);tri(b[i],b[j],a[j],col)
 }};
 const low=layer(lip,-.17),side=layer(outline,-.1),top=layer(outline,.19),edge=layer(lip,.25),inner=layer(rim,.25),floor=layer(plate,.2);
 band(low,side,BLUE);band(side,top,BLUE);band(top,edge,BLUE);
 for(let i=0;i<edge.length;i++){const j=(i+1)%edge.length;tri(edge[i],edge[j],inner[i],BLUE[0]);tri(inner[i],inner[j],edge[j],BLUE[0])}
 band(inner,floor,INK);
 const centre=body(0,.2,0);for(let i=0;i<floor.length;i++)tri(centre,floor[i],floor[(i+1)%floor.length],INK[1]);
 joint(body(0,.24,.37),.155+.035*pulse,SUN,.75);
 shadows.body=top;
 if(renderer){upload();renderer.render(world,cam);return}
 // The same Three.js corners and camera on devices without GPU access.
 if(soft!==front)soft.clearRect(0,0,W,H);
 const seen=new Map(),z=p=>{if(!seen.has(p))seen.set(p,screen(p));return seen.get(p)};
 const depth=([,...p])=>p.reduce((s,q)=>s+z(q).z,0)/3;
 for(const [,[col,a,b,c]] of faces.map(f=>[depth(f),f]).sort((a,b)=>b[0]-a[0])){
  soft.beginPath();soft.moveTo(z(a).x,z(a).y);soft.lineTo(z(b).x,z(b).y);soft.lineTo(z(c).x,z(c).y);soft.closePath();
  soft.fillStyle=soft.strokeStyle='#'+col.toString(16).padStart(6,'0');soft.lineWidth=.8;soft.fill();soft.stroke()
 }
}
