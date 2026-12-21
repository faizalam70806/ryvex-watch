// Low-poly shell, tapered limbs and a separate wire layer, batched in two draws.
const world=new THREE.Scene(),cam=new THREE.OrthographicCamera(-1,1,1,-1,.1,180);
const stage=$('scene'),field=$('grid').getContext('2d'),front=$('fx').getContext('2d');
let renderer=null,soft=null;
try{
 const opts={antialias:true,alpha:true,powerPreference:'low-power'};
 const context=$('gl').getContext('webgl2',opts)||$('gl').getContext('webgl',opts);
 if(context)renderer=new THREE.WebGLRenderer({...opts,canvas:$('gl'),context});
}catch(e){console.warn('Using projected geometry',e)}
if(!renderer)soft=$('gl').getContext('2d')||front;
const faces=[],edges=[],lights=[],shadows=[];
function batch(isLine){
 const g=new THREE.BufferGeometry(),max=24000,buf=new Float32Array(max*3),rgb=new Float32Array(max*3);
 for(const [name,v] of [['position',buf],['color',rgb]])g.setAttribute(name,new THREE.BufferAttribute(v,3).setUsage(THREE.DynamicDrawUsage));
 const obj=isLine?new THREE.LineSegments(g,new THREE.LineBasicMaterial({vertexColors:true})):new THREE.Mesh(g,new THREE.MeshBasicMaterial({vertexColors:true,side:THREE.DoubleSide,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1}));
 obj.frustumCulled=false;world.add(obj);
 return data=>{
  let i=0;for(const el of data){const c=el[0];for(let j=1;j<el.length;j++){const p=el[j];buf[i]=p.x;rgb[i++]=(c>>16)/255;buf[i]=p.y;rgb[i++]=((c>>8)&255)/255;buf[i]=p.z;rgb[i++]=(c&255)/255}}
  g.setDrawRange(0,i/3);g.attributes.position.needsUpdate=g.attributes.color.needsUpdate=true;
 }
}
const uploadFaces=batch(false),uploadEdges=batch(true);
const tri=(a,b,c,col)=>faces.push([col,a,b,c]), wire=(a,b,col=0x98b5b3)=>edges.push([col,a,b]);
const blend=(a,b,t)=>a.clone().lerp(b,t),sideVec=vec(1,0,0),up=vec(0,1,0);
function strut(a,b,r,r2,trim=0x91afaf,dark=false){
 const axis=b.clone().sub(a).normalize(),u=vec().crossVectors(axis,Math.abs(axis.y)>.95?sideVec:up).normalize(),v=vec().crossVectors(u,axis);
 const quad=(p,w)=>[p.clone().addScaledVector(v,w),p.clone().addScaledVector(u,w*.78),p.clone().addScaledVector(v,-w),p.clone().addScaledVector(u,-w*.78)];
 const m=quad(a,r),n=quad(b,r2),colors=dark?[0x1c3737,0x142023,0x101920,0x223338]:[0x54676d,0x1a272c,0x09161a,0x243739];
 for(let i=0;i<4;i++){let j=(i+1)%4;tri(m[i],m[j],n[i],colors[i]);tri(n[i],n[j],m[j],colors[i]);wire(m[i],n[i],i===2?0x38464d:trim);wire(m[i],m[j],trim)}
}
function joint(c,r,color){
 const a=c.clone().add(vec(0,r,0)),b=c.clone().add(vec(0,-r,0));
 const ring=[vec(r,0,0),vec(0,0,r),vec(-r,0,0),vec(0,0,-r)].map(p=>p.add(c));
 for(let i=0;i<4;i++){let j=(i+1)%4;tri(a,ring[i],ring[j],i%2?color:0x28615b);tri(b,ring[i],ring[j],0x17282b);wire(a,ring[i],color)}
}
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
 faces.length=edges.length=lights.length=shadows.length=0;
 const checkPulse=mode==='scan'?Math.sin(Math.PI*tick/duration):0;
 const base=.6+.032*Math.sin(cycle*TAU*2)*velocity*.45-.14*checkPulse;
 const body=(x,y,z)=>local(x*1.04,base+y-z*.04,z*1.04);
 for(const l of legs){
  const {i,sign:s,foot:f}=l,a=body(.285*s,-.04,.43-.287*i);
  const b=body([.54,.69,.69,.53][i]*s,.08,[.72,.29,-.29,-.73][i]);
  const rad=f.clone().sub(b),d=rad.length();rad.normalize();
  const normal=up.clone().addScaledVector(rad,-rad.y).normalize();
  // Two-link inverse kinematics in the plane through the hip, foot and up vector.
  const thigh=(i===0||i===3)?1.12:1.02,tibia=thigh+.37;
  const adj=clamp((d*d+thigh*thigh-tibia*tibia)/(2*d),0,thigh);
  const k=b.clone().addScaledVector(rad,adj).addScaledVector(normal,Math.sqrt(Math.max(0,thigh*thigh-adj*adj)));
  const ankle=blend(k,f,.57).addScaledVector(rad,.09);
  strut(a,b,.102,.076,0x8caaa9,true);strut(b,k,.078,.055,0xc5d3d2);
  strut(blend(b,k,.14),blend(b,k,.21),.087,.085,0x73ffda);
  strut(k,ankle,.062,.041,0xb4c9c8,true);strut(ankle,f,.042,.006,0x94afae);
  joint(k,.093,0xbdd3d0);joint(b,.075,0x65e8bf);joint(ankle,.049,0x99b0ae);
  lights.push([k.clone().add(vec(0,.08,0)),.12,mint,.42],[f,.07,mint,.73]);
  shadows.push([a,b,k,ankle,f])
 }
 // Carapace: faceted sections, edge inlays and layered emerald chevrons.
 const rings=[[-1.07,.018,.13,.1],[-.67,.37,.33,-.02],[-.25,.465,.42,-.15],[.16,.37,.33,-.17],[.39,.30,.26,-.14],[.64,.29,.22,-.13],[.83,.17,.09,-.07]].map(([z,w,t,b])=>[body(0,t,z),body(w*.72,t*.67,z),body(w,t*.13,z),body(w*.62,b,z),body(0,b-.06,z),body(-w*.62,b,z),body(-w,t*.13,z),body(-w*.72,t*.67,z)]);
 for(let i=1;i<rings.length;i++){
  const m=rings[i-1],n=rings[i];
  for(let j=0;j<8;j++){
   const u=(j+1)%8;
   tri(m[j],m[u],n[j],[0x244945,0x112326,0x0a1419,0x10181c,0x0a1419,0x101d21,0x23393c,0x0a2624][j]);
   tri(n[j],n[u],m[u],j===7?0x19403b:0x0c191d);
   wire(m[j],n[j],j===0?0x83ffdc:0x96b7af);wire(n[j],n[u],i===4?0x65f9ca:0x5c7879)
  }
 }
 for(const s of [-1,1]){
   const a=body(.337*s,.27,-.47),b=body(0,.393,.098),c=body(0,.42,-.075);
   tri(a,b,c,0x73ffce);wire(a,b,0xa6ffef);
   const d=body(.32*s,.26,-.1),e=body(0,.304,.37);
   tri(d,e,body(0,.345,.24),0x2acc98);wire(d,e,0x9cffdd);
   const eye=body(.143*s,.172,.75);
   joint(eye,.066,0xffc85c);lights.push([eye,.25,amber,1]);
   strut(body(.16*s,0,.71),body(.19*s,-.08,.88),.045,.028);strut(body(.19*s,-.08,.88),body(.083*s,-.13,1.02),.028,.003);
 }
 lights.push([body(0,.43,-.15),.59,mint,.36]);
 if(renderer){
   uploadFaces(faces);uploadEdges(edges);renderer.render(world,cam)
 }else{
   // The same Three.js vertices and camera on devices without GPU access.
   if(soft!==front)soft.clearRect(0,0,W,H);
   const project=new Map(),z=p=>{if(!project.has(p))project.set(p,screen(p));return project.get(p)};
   const order=e=>e.slice(1).reduce((s,p)=>s+z(p).z,0)/(e.length-1)-(e.length===3?.00045:0);
   const all=faces.concat(edges).map(e=>[order(e),e]).sort((a,b)=>b[0]-a[0]);
   for(const [,item] of all){
    const [col,a,b,c]=item;soft.beginPath();soft.moveTo(z(a).x,z(a).y);soft.lineTo(z(b).x,z(b).y);
    const color='#'+col.toString(16).padStart(6,'0');
    if(c){soft.lineTo(z(c).x,z(c).y);soft.fillStyle=color;soft.fill()}else{soft.strokeStyle=color;soft.lineWidth=.8;soft.stroke()}
   }
 }
}
