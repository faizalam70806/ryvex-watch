'use strict';
// Saved lists live in this browser and in the address fragment. Nothing is sent anywhere.
const $=id=>document.getElementById(id), KEY='ryvex-watches', MOST=20;
const {repo,topics}=JSON.parse($('topics').textContent);
const tables=new Map(), rules={};
let data, watching=new Set();

function make(tag,text,props={}){
 const el=document.createElement(tag);
 if(text)el.textContent=text;
 return Object.assign(el,props)
}
const pickers=$('pickers'), web=$('web');
const target=()=>pickers.elements.python.value+'-'+pickers.elements.computer.value;
const runtime=where=>data.targets[where].replace(' · ',' on ').replace('.0 ',' ');
function aim(where){[pickers.elements.python.value,pickers.elements.computer.value]=where.split('-')}
const delay=status=>status==='match'?1800:86400;
async function get(path){
 const r=await fetch(path,{cache:'no-cache'});
 if(!r.ok)throw new Error('The recorded checks did not load. Reload the page to try again.');
 return r.json()
}
function table(name){
 if(!tables.has(name))tables.set(name,get('releases/'+name+'.json').catch(e=>{tables.delete(name);throw e}));
 return tables.get(name)
}
// Same order of precedence as the recorded state: failure, age, settling, result.
async function result(name,where,rule){
 const project=data.projects[name], found=project?.targets[where];
 if(!found)return {shown:'waiting'};
 const old=Date.now()/1000-project.checked>=data.stale;
 if(!rule)return {...found,shown:project.error?'error':old?'stale':found.shown};
 const own=select(await table(name),where,rule);
 const settling=own.first&&own.status!=='withdrawn'&&project.checked-own.first<delay(own.status);
 return {...own,reason:own.version?'':'No stable release fits this version rule.',
  shown:project.error?'error':old?'stale':settling?'pending':own.status}
}

// A link is only a list of known names, a target, version rules and a title.
function pack({name,target,rules}){
 const q=new URLSearchParams({target});
 if(name)q.set('name',name);
 for(const [project,rule] of Object.entries(rules))q.set(project,rule);
 return '#'+q
}
function clean(raw){
 if(!raw||typeof raw!=='object'||!data.targets[raw.target])return null;
 const kept={};
 for(const project of Object.keys(data.projects)){
  if(!raw.rules||!Object.hasOwn(raw.rules,project))continue;
  try{parseRule(String(raw.rules[project]));kept[project]=String(raw.rules[project]).trim()}catch{kept[project]=''}
 }
 return Object.keys(kept).length?{name:String(raw.name||'').slice(0,48),target:raw.target,rules:kept,last:raw.last}:null
}
function unpack(hash){
 const q=new URLSearchParams(hash.replace(/^#/,''));
 return clean({name:q.get('name'),target:q.get('target'),rules:Object.fromEntries(q)})
}
function saved(){
 try{const list=JSON.parse(localStorage.getItem(KEY)||'[]');return Array.isArray(list)?list.map(clean).filter(Boolean):[]}catch{return []}
}
function store(list){
 try{localStorage.setItem(KEY,JSON.stringify(list));return true}catch{return false}
}
const current=()=>({name:$('name').value.trim(),target:target(),rules:Object.fromEntries([...watching].map(p=>[p,rules[p]||'']))});

function open(watch){
 watching=new Set(Object.keys(watch.rules));
 for(const p of Object.keys(rules))delete rules[p];
 Object.assign(rules,watch.rules);
 aim(watch.target);$('name').value=watch.name;
 $('find').value='';find();
 for(const li of $('rows').children){
  li.querySelector('[type=checkbox]').checked=watching.has(li.dataset.project);
  if(!li.querySelector('.panel').hidden)toggle(li,false)
 }
 return draw()
}

// The dial is a wheel with one segment per package. Filled segments have a wheel.
const SVG='http://www.w3.org/2000/svg';
function dial(answers,box){
 const n=answers.length, old=box?.firstElementChild;
 if(old?.childElementCount===n){answers.forEach((yes,i)=>old.children[i].setAttribute('class',yes?'yes':'no'));return old}
 const svg=document.createElementNS(SVG,'svg'), gap=n>1?Math.min(12,110/n):0;
 svg.setAttribute('viewBox','0 0 120 120');svg.setAttribute('aria-hidden','true');
 answers.forEach((yes,i)=>{
  const c=document.createElementNS(SVG,'circle');
  const set={cx:60,cy:60,r:50,pathLength:360,'stroke-dasharray':(360/n-gap)+' '+(360-360/n+gap),'stroke-dashoffset':-(360/n*i+gap/2),class:yes?'yes':'no'};
  for(const [k,v] of Object.entries(set))c.setAttribute(k,v);
  svg.append(c)
 });
 box?.replaceChildren(svg);
 return svg
}
function weave(where,results){
 for(const ring of web.querySelectorAll('.ring'))ring.classList.toggle('on',ring.dataset.target===where);
 web.classList.toggle('chosen',watching.size>0);
 for(const thread of web.querySelectorAll('.thread')){
  const name=thread.dataset.project, project=data.projects[name];
  thread.classList.toggle('mine',watching.has(name));
  for(const knot of thread.querySelectorAll('.knot')){
   const on=knot.dataset.target===where, old=Date.now()/1000-project.checked>=data.stale;
   knot.setAttribute('class','knot '+(on?results.get(name).shown:old?'stale':project.targets[knot.dataset.target]?.shown||'waiting')+(on?' on':''))
  }
 }
}
let facing=0;
function face(name){
 const turn=Number(web.querySelector('[data-project="'+name+'"]').dataset.turn);
 // Take the short way round.
 facing+=((turn-facing)%360+540)%360-180;
 $('spider').style.transform='rotate('+facing+'deg)'
}

const list=names=>names.length<2?names.join(''):names.length>4?names.slice(0,3).join(', ')+' and '+(names.length-3)+' more':names.slice(0,-1).join(', ')+' and '+names.at(-1);
function verdict(results){
 const names=[...results.keys()], ready=names.filter(n=>results.get(n).shown==='match');
 const unsure=names.filter(n=>['error','stale','waiting','pending','unknown'].includes(results.get(n).shown));
 const blocked=names.filter(n=>!ready.includes(n)&&!unsure.includes(n));
 if(ready.length===names.length)return [names.length===1?names[0]+' has a wheel':'All '+names.length+' have wheels','Nothing in this list blocks the move to '+runtime(target())+'.'];
 if(names.length===1&&blocked.length)return [names[0]+' has no wheel yet','Wait before moving to '+runtime(target())+'. pip may try to build it from source, which often fails on Windows.'];
 const why=[];
 if(blocked.length)why.push(list(blocked)+(blocked.length===1?' has':' have')+' no matching wheel.');
 if(unsure.length)why.push('No settled result yet for '+list(unsure)+'.');
 return [ready.length+' of '+names.length+(ready.length===1?' has a wheel':' have wheels'),why.join(' ')]
}
// On narrow screens the answer sits below the list, so a bar repeats it until you reach it.
// The bar floats above the page. Showing it never changes the page's height.
let answerAhead=true;
const bar=()=>$('brief').classList.toggle('on',watching.size>0&&answerAhead);
new IntersectionObserver(([entry])=>{
 answerAhead=!entry.isIntersecting&&entry.boundingClientRect.top>0;bar()
}).observe($('answer'));
$('brief').onclick=e=>{e.preventDefault();$('answer').scrollIntoView();$('answer').focus({preventScroll:true})};
let turn=0;
async function draw(){
 const mine=++turn, where=target(), results=new Map();
 const names=Object.keys(data.projects);
 let found;
 try{
  found=await Promise.all(names.map(n=>result(n,where,watching.has(n)?rules[n]:'')));
 }catch(e){if(mine===turn){$('verdict').textContent='No answer yet';$('why').textContent=e.message}return}
 if(mine!==turn)return;
 names.forEach((n,i)=>results.set(n,found[i]));
 for(const li of $('rows').children){
  const r=results.get(li.dataset.project), state=li.querySelector('.state');
  li.querySelector('.version').textContent=r.version||'';
  state.className='state '+r.shown;state.textContent=data.labels[r.shown];
  li.found=r;
  if(!li.querySelector('.panel').hidden)describe(li)
 }
 const chosen=watching.size?names.filter(n=>watching.has(n)):names;
 weave(where,results);
 dial(chosen.map(n=>results.get(n).shown==='match'),$('dial'));
 $('clear').hidden=!watching.size;
 const [head,why]=verdict(new Map(chosen.map(n=>[n,results.get(n)])));
 $('verdict').textContent=$('brief-text').textContent=head;
 bar();
 $('why').textContent=why+(watching.size?'':' Pick the packages you use to see your own answer.');
 $('tools').hidden=!watching.size;
 if($('mail')&&topics[where])$('mail').href=repo+'/issues/'+topics[where];
 const feeds=watching.size&&watching.size<=8?chosen.map(n=>[n,where+'/'+n]):[['All packages',where]];
 $('feeds').replaceChildren(...feeds.map(([label,path])=>{const li=make('li');li.append(make('a',label,{href:'feeds/'+path+'.xml'}));return li}));
 history.replaceState(null,'',watching.size?pack(current()):location.pathname);
 count();find();
 await Promise.all([across(chosen,mine),plan(chosen,results,mine)])
}

// The same list on all four targets. Choosing one moves the whole page to it.
async function across(chosen,mine){
 for(const b of $('each').children){
  const where=b.dataset.target;
  const shown=await Promise.all(chosen.map(n=>result(n,where,watching.has(n)?rules[n]:''))).catch(()=>[]);
  if(mine!==turn)return;
  const ready=shown.filter(r=>r.shown==='match').length;
  b.setAttribute('aria-pressed',where===target());b.querySelector('b').textContent=ready+' of '+chosen.length;
  b.classList.toggle('full',ready===chosen.length);b.querySelector('i').style.transform='scaleX('+ready/chosen.length+')'
 }
}
$('each').onclick=e=>{const b=e.target.closest('button');if(b){aim(b.dataset.target);draw()}};

const settled=s=>!!s&&!['error','stale','waiting','pending','unknown'].includes(s);
// One line per package: what to install, change or wait for. Also the text that gets copied.
function step(name,r,rule,{from,newest}){
 if(!settled(r.shown))return {rank:1,shown:r.shown,say:r.shown==='pending'?['Kestrel is confirming a new result.']:['No recent result. Try again later.'],line:'# '+name+': no settled result yet'};
 if(r.shown==='match')return rule
  ?{rank:2,shown:'match',say:['Keep your limit. Version ',r.version,' fits it.'],line:name+rule}
  :{rank:2,shown:'match',say:['Use ',from||r.version,' or newer.'],line:name+'>='+(from||r.version)};
 if(from)return {rank:0,shown:r.shown,say:['Move to ',from,' or newer.'],line:name+'>='+from};
 if(newest)return {rank:0,shown:r.shown,say:['Use ',newest,'. Later releases have no wheel yet.'],line:name+'=='+newest};
 return {rank:0,shown:r.shown,say:['Wait. No release has a wheel yet.'],line:'# '+name+': no wheel yet'}
}
let lines=[], unheard=[];
async function plan(chosen,results,mine){
 if(!watching.size){$('plan').hidden=true;return}
 let steps;
 try{
  steps=await Promise.all(chosen.map(async n=>({name:n,rule:rules[n]||'',...step(n,results.get(n),rules[n]||'',reach(await table(n),target()))})))
 }catch{if(mine===turn)$('plan').hidden=true;return}
 if(mine!==turn)return;
 steps.sort((a,b)=>a.rank-b.rank);
 const change=steps.filter(s=>s.rank===0).length, where=runtime(target());
 $('plan-for').textContent=change?(change===steps.length?(change===1?'This package needs':'All '+change+' packages need'):change+' of '+steps.length+(change===1?' packages needs':' packages need'))+' a change before '+where+'.':steps.every(s=>s.rank===2)?'Nothing blocks '+where+'. These versions have wheels.':'No blockers found for '+where+', but some results are not settled.';
 $('steps').replaceChildren(...steps.map(s=>{
  const li=make('li','',{className:s.rank?'':'todo'}), say=make('p');
  say.append(...s.say.map((t,i)=>i===1?make('b',t):t));
  li.append(make('span',data.labels[s.shown],{className:'state '+s.shown}),make('h3',s.name),make('code',s.rule),say);
  return li
 }));
 lines=['# '+where+', from Ryvex on '+new Date().toISOString().slice(0,10),...[...steps].sort((a,b)=>a.name<b.name?-1:1).map(s=>s.line)];
 $('plan').hidden=false
}
$('copy-plan').onclick=()=>copy([...lines,...(unheard.length?['# Not checked: '+unheard.join(', ')]:[])].join('\n')+'\n','Copied '+(lines.length-1)+(lines.length===2?' line.':' lines.'));

function describe(li){
 const name=li.dataset.project, r=li.found, about=li.querySelector('.about');
 if(!r)return;
 const lines=[];
 if(r.reason)lines.push(make('p',r.reason));
 if(r.file){const p=make('p');p.append(make('code',r.file));lines.push(p)}
 if(r.next)lines.push(make('p','A newer check found version '+(r.next.version||'unknown')+': '+data.labels[r.next.status].toLowerCase()+'. Kestrel is waiting for a second check.'));
 if(r.shown==='error')lines.push(make('p','The latest check failed: '+data.projects[name].error+'.',{className:'wrong'}));
 if(r.shown==='stale')lines.push(make('p','The last successful check was '+ago(data.projects[name].checked)+', so this may have changed.'));
 about.replaceChildren(...lines)
}
function toggle(li,show){
 const panel=li.querySelector('.panel'), name=li.dataset.project;
 panel.hidden=!show;li.classList.toggle('open',show);
 const more=li.querySelector('.more');
 more.setAttribute('aria-expanded',show);more.setAttribute('aria-label',(show?'Hide':'Show')+' details for '+name);
 if(!show)return;
 const about=make('div','',{className:'about'}), label=make('label','Only these versions'), note=make('p','',{className:'wrong'});
 const input=make('input','',{value:rules[name]||'',placeholder:'>=2,<3',maxLength:64,spellcheck:false,autocomplete:'off'});
 note.setAttribute('role','alert');label.append(input);
 input.onchange=()=>{
  try{parseRule(input.value);note.textContent=''}catch(e){note.textContent=e.message;return}
  rules[name]=input.value.trim();
  if(rules[name]&&!watching.has(name)){watching.add(name);li.querySelector('[type=checkbox]').checked=true}
  draw()
 };
 panel.replaceChildren(about,label,note,make('a','All results and history',{href:'packages/'+name+'/'}));
 describe(li)
}

// A list keeps its identity while other tabs add, change or remove lists.
const same=(a,b)=>a.name===b.name&&a.target===b.target&&pack(a)===pack(b);
let pass=0;
async function drawSaved(){
 const mine=++pass, rows=[], seen=[];
 for(const w of saved()){
  const names=Object.keys(w.rules), title=w.name||list(names), li=make('li'), text=make('div'), wheel=make('div','',{className:'dial'}), buttons=make('div');
  let states;
  try{states=await Promise.all(names.map(n=>result(n,w.target,w.rules[n])))}catch{states=names.map(()=>({shown:'waiting'}))}
  const yes=states.map(s=>s.shown==='match'), now=Object.fromEntries(names.map((n,k)=>[n,states[k].shown]));
  wheel.append(dial(yes));
  text.append(make('h3',title),make('p',yes.filter(Boolean).length+' of '+names.length+' with wheels for '+runtime(w.target)));
  // Compare settled results only. A late or failed check is not news.
  const last=w.last&&typeof w.last==='object'?w.last:{};
  const gained=names.filter(n=>settled(last[n])&&last[n]!=='match'&&now[n]==='match');
  const lost=names.filter(n=>last[n]==='match'&&settled(now[n])&&now[n]!=='match');
  if(gained.length)text.append(make('p','Since your last visit: '+list(gained)+' gained a wheel.',{className:'news'}));
  if(lost.length)text.append(make('p','Since your last visit: '+list(lost)+' lost a matching wheel.',{className:'wrong'}));
  seen.push({...w,last:{...last,...Object.fromEntries(Object.entries(now).filter(([,s])=>settled(s)))}});
  const show=make('button','Open',{type:'button',onclick:()=>{open(w);$('board').scrollIntoView()}});
  const drop=make('button','Remove',{type:'button',onclick:()=>{
   const before=saved();store(before.filter(x=>!same(x,w)));drawSaved();
   toast('Removed '+title+'.','Undo',()=>{const now=saved();if(!now.some(x=>same(x,w)))now.splice(before.findIndex(x=>same(x,w)),0,w);store(now);drawSaved()})
  }});
  for(const b of [show,drop])b.setAttribute('aria-label',b.textContent+' '+title);
  buttons.append(show,drop);li.append(wheel,text,buttons);rows.push(li)
 }
 if(mine!==pass)return;
 // Read again before writing. Another tab may have changed the lists while results loaded.
 if(seen.length)store(saved().map(x=>seen.find(w=>same(w,x))||x));
 $('saved').hidden=!rows.length;$('saved-list').replaceChildren(...rows)
}
window.addEventListener('storage',e=>{if(e.key===KEY)drawSaved()});

$('save').onclick=async()=>{
 const all=saved(), w=current(), at=all.findIndex(x=>x.name===w.name&&x.target===w.target&&(w.name||pack(x)===pack(w)));
 if(at<0&&all.length>=MOST)return toast('This browser already has '+MOST+' lists. Remove one first.');
 if(at<0)all.unshift(w);else all[at]=w;
 if(!store(all))return toast('This browser blocks storage. Copy the link instead.');
 await drawSaved();toast(at<0?'Saved in this browser.':'Updated your saved list.','See lists',()=>$('saved').scrollIntoView())
};
$('share').onclick=()=>copy(location.origin+location.pathname+pack(current()),'Link copied. It holds this list.');
$('name').onkeydown=e=>{if(e.key==='Enter')$('save').click()};
$('name').onchange=()=>draw();
pickers.onchange=()=>draw();
pickers.onsubmit=e=>e.preventDefault();
let show='all';
const kinds={all:()=>true,match:li=>li.found?.shown==='match',gap:li=>settled(li.found?.shown)&&li.found.shown!=='match',mine:li=>watching.has(li.dataset.project)};
function count(){
 for(const b of $('filters').querySelectorAll('[data-show]')){
  b.querySelector('b').textContent=[...$('rows').children].filter(kinds[b.dataset.show]).length;
  b.setAttribute('aria-pressed',b.dataset.show===show)
 }
}
function find(){
 const text=$('find').value.trim().toLowerCase().replace(/[\s_.]+/g,'-');let shown=0,named=0;
 for(const li of $('rows').children){
  const fits=li.dataset.project.includes(text);
  li.hidden=!fits||!kinds[show](li);shown+=!li.hidden;named+=fits
 }
 $('missing').hidden=named>0;
 $('none').hidden=shown>0||!named;
 $('none').textContent=show==='mine'?'You have not picked a package yet.':show==='gap'?'Every package here has a wheel for this target.':'No package here has a wheel for this target.'
}
$('filters').onclick=e=>{const b=e.target.closest('[data-show]');if(b){show=b.dataset.show;count();find()}};
$('find').oninput=()=>{if(show!=='all'){show='all';count()}find()};
document.addEventListener('keydown',e=>{
 if(e.key==='/'&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.target.closest('input,textarea,dialog')){e.preventDefault();$('find').focus()}
 if(e.key==='Escape'&&e.target===$('find')){$('find').value='';find()}
});
// Replacing a list keeps the old one a click away.
function swap(next,said){
 const before=current(), had=watching.size;
 unheard=[];open(next);
 had?toast(said,'Undo',()=>open(before)):toast(said)
}
function pick(name,on){
 on?watching.add(name):watching.delete(name);
 $('rows').querySelector('[data-project="'+name+'"] [type=checkbox]').checked=on;
 face(name);draw()
}
web.onclick=e=>{
 const name=data&&e.target.closest('.thread')?.dataset.project;
 if(name)pick(name,!watching.has(name))
};
$('starters').onclick=e=>{
 const b=e.target.closest('button');
 if(b)swap({name:'',target:target(),rules:Object.fromEntries(b.dataset.pick.split(',').map(p=>[p,'']))},'Now showing '+b.textContent+'.')
};
$('clear').onclick=()=>swap({name:'',target:target(),rules:{}},'List cleared.');
const resting=$('read').textContent;
let near='';
// Only a real movement counts. Scrolling past the web must not wake it.
web.onpointermove=e=>{
 const name=data&&e.pointerType==='mouse'&&e.target.closest('.thread')?.dataset.project;
 if(!name||name===near)return;
 near=name;
 const r=$('rows').querySelector('[data-project="'+name+'"]').found;
 face(name);if(r)$('read').textContent=name+' '+(r.version||'')+': '+data.labels[r.shown].toLowerCase()
};
web.onpointerleave=()=>{near='';$('read').textContent=resting};

// Reading a requirements file.
const paster=$('paster');let heard;
function listen(){
 heard=readRequirements($('lines').value,Object.keys(data.projects));
 const mine=Object.keys(heard.found), box=$('heard'), out=[];
 if(mine.length)out.push(make('p',mine.length===1?'Ryvex checks 1 of these packages: '+mine[0]+'.':'Ryvex checks '+mine.length+' of these packages: '+list(mine)+'.',{className:'good'}));
 for(const [asked,name] of heard.inside)out.push(make('p',asked+' installs '+name+', the part that needs a wheel, so Ryvex checks that.'));
 if(heard.loose.length)out.push(make('p','Ryvex cannot follow the version limit on '+list(heard.loose)+', so it uses the latest release.'));
 if(heard.others.length)out.push(make('p','Not covered: '+list(heard.others)+'.'));
 if(!out.length&&$('lines').value.trim())out.push(make('p','No package names found. Put one package on each line.'));
 box.replaceChildren(...out);
 $('use').disabled=!mine.length;$('use').textContent=mine.length?'Check '+mine.length+(mine.length===1?' package':' packages'):'Check packages'
}
for(const b of document.querySelectorAll('[data-paste]')){b.hidden=true;b.onclick=()=>{listen();paster.showModal();$('lines').focus()}}
$('lines').oninput=listen;
$('leave').onclick=()=>paster.close();
paster.onclick=e=>{if(e.target===paster)paster.close()};
$('sample').onclick=()=>{$('lines').value='numpy==2.3.1\npandas>=2.2,<3\npyarrow==21.0.0\npydantic==2.11\nfastapi>=0.115\nflask==3.1.0\n';listen()};
async function take(file){
 if(!file)return;
 if(file.size>4e5){$('heard').replaceChildren(make('p','That file is too large. Paste only the package lines.'));return}
 $('lines').value=await file.text();listen()
}
$('file').onchange=e=>{take(e.target.files[0]);e.target.value=''};
paster.ondragover=e=>{e.preventDefault();paster.classList.add('over')};
paster.ondragleave=()=>paster.classList.remove('over');
paster.ondrop=e=>{e.preventDefault();paster.classList.remove('over');take(e.dataTransfer.files[0])};
$('use').onclick=()=>{
 paster.close();show='mine';
 swap({name:$('name').value.trim(),target:target(),rules:heard.found},'Checking '+Object.keys(heard.found).length+(Object.keys(heard.found).length===1?' package':' packages')+' from your file.');
 unheard=heard.others;
 $('board').scrollIntoView()
};
window.addEventListener('hashchange',()=>{const w=unpack(location.hash);if(w)open(w)});

(async()=>{
 try{data=await get('summary.json')}catch{$('missing').hidden=false;$('missing').textContent='The live results did not load, so this list may be out of date. Reload the page to choose packages.';return}
 for(const li of $('rows').children){
  const name=li.dataset.project, box=li.querySelector('[type=checkbox]');
  const more=make('button','',{type:'button',className:'more icon'});
  more.setAttribute('aria-expanded','false');more.setAttribute('aria-label','Show details for '+name);
  more.onclick=()=>toggle(li,li.querySelector('.panel').hidden);
  li.querySelector('.more').replaceWith(more);
  box.hidden=false;box.onchange=()=>pick(name,box.checked);
 }
 $('starters').hidden=$('filters').hidden=$('answer').hidden=pickers.hidden=false;web.classList.add('live');
 for(const b of document.querySelectorAll('[data-paste]'))b.hidden=false;
 const linked=unpack(location.hash);
 await (linked?open(linked):draw());
 drawSaved()
})();
