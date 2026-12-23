'use strict';
// Watches live in this browser and in the address fragment. Nothing is sent anywhere.
const $=id=>document.getElementById(id), KEY='ryvex-watches', MOST=20;
const {repo,topics}=JSON.parse($('topics').textContent);
const tables=new Map(), rules={};
let data, watching=new Set();

function make(tag,text,props={}){
 const el=document.createElement(tag);
 if(text)el.textContent=text;
 return Object.assign(el,props)
}
const target=()=>$('target').value;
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
 $('target').value=watch.target;$('name').value=watch.name;
 for(const li of $('rows').children){
  li.querySelector('[type=checkbox]').checked=watching.has(li.dataset.project);
  if(!li.querySelector('.panel').hidden)toggle(li,false)
 }
 return draw()
}

const list=names=>names.length<2?names.join(''):names.length>4?names.slice(0,3).join(', ')+' and '+(names.length-3)+' more':names.slice(0,-1).join(', ')+' and '+names.at(-1);
function verdict(results){
 const names=[...results.keys()], ready=names.filter(n=>results.get(n).shown==='match');
 const unsure=names.filter(n=>['error','stale','waiting','pending','unknown'].includes(results.get(n).shown));
 const blocked=names.filter(n=>!ready.includes(n)&&!unsure.includes(n));
 if(ready.length===names.length)return [names.length===1?names[0]+' has a wheel':'All '+names.length+' have wheels','Nothing in this list blocks the move to '+data.targets[target()].replace(' · ',' on ')+'.'];
 const why=[];
 if(blocked.length)why.push(list(blocked)+(blocked.length===1?' has':' have')+' no matching wheel.');
 if(unsure.length)why.push('No settled result yet for '+list(unsure)+'.');
 return [ready.length+' of '+names.length+(names.length===1||ready.length===1?' has a wheel':' have wheels'),why.join(' ')]
}
// On narrow screens the answer sits below the list, so a bar repeats it until it is in view.
let answerSeen=false;
new IntersectionObserver(([entry])=>{
 answerSeen=entry.isIntersecting;
 $('brief').hidden=!watching.size||answerSeen
}).observe($('answer'));
$('brief').onclick=e=>{e.preventDefault();$('answer').scrollIntoView();$('answer').focus({preventScroll:true})};
let turn=0;
async function draw(){
 const mine=++turn, where=target(), results=new Map();
 const names=Object.keys(data.projects);
 let found;
 try{
  found=await Promise.all(names.map(n=>result(n,where,watching.has(n)?rules[n]:'')));
 }catch(e){if(mine===turn)$('why').textContent=e.message;return}
 if(mine!==turn)return;
 names.forEach((n,i)=>results.set(n,found[i]));
 for(const li of $('rows').children){
  const r=results.get(li.dataset.project), state=li.querySelector('.state');
  li.querySelector('.version').textContent=r.version||'';
  state.className='state '+r.shown;state.textContent=data.labels[r.shown];
  li.found=r;
  if(!li.querySelector('.panel').hidden)describe(li)
 }
 const chosen=watching.size?[...watching]:names;
 const [head,why]=verdict(new Map(chosen.map(n=>[n,results.get(n)])));
 $('verdict').textContent=$('brief-text').textContent=head;
 $('brief').hidden=!watching.size||answerSeen;
 $('why').textContent=why+(watching.size?'':' Tick the packages you use to see your own answer.');
 $('tools').hidden=!watching.size;
 if(topics[where])$('mail').href=repo+'/issues/'+topics[where];
 const feeds=watching.size&&watching.size<=8?chosen.map(n=>[n,where+'/'+n]):[['All packages for this target',where]];
 $('feeds').replaceChildren(...feeds.map(([label,path])=>{const li=make('li');li.append(make('a',label,{href:'feeds/'+path+'.xml'}));return li}));
 history.replaceState(null,'',watching.size?pack(current()):location.pathname);
}

function describe(li){
 const name=li.dataset.project, r=li.found, about=li.querySelector('.about');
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
 panel.hidden=!show;li.querySelector('.more').setAttribute('aria-expanded',show);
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
 panel.replaceChildren(about,label,note,make('a','All targets and history',{href:'packages/'+name+'/'}));
 describe(li)
}

async function drawSaved(){
 const watches=saved(), rows=[];
 for(const [i,w] of watches.entries()){
  const names=Object.keys(w.rules), li=make('li'), text=make('div');
  let states;
  try{states=await Promise.all(names.map(n=>result(n,w.target,w.rules[n])))}catch{states=names.map(()=>({shown:'waiting'}))}
  const ready=states.filter(s=>s.shown==='match').length, now=Object.fromEntries(names.map((n,k)=>[n,states[k].shown]));
  text.append(make('h3',w.name||list(names)),make('p',ready+' of '+names.length+' with wheels, '+data.targets[w.target].replace(' · ',' on ')));
  // Compare settled results only. A late or failed check is not news.
  const settled=s=>s&&!['error','stale','waiting','pending','unknown'].includes(s);
  const last=w.last&&typeof w.last==='object'?w.last:{};
  const gained=names.filter(n=>settled(last[n])&&last[n]!=='match'&&now[n]==='match');
  const lost=names.filter(n=>last[n]==='match'&&settled(now[n])&&now[n]!=='match');
  if(gained.length)text.append(make('p','Since your last visit: '+list(gained)+' gained a wheel.',{className:'news'}));
  if(lost.length)text.append(make('p','Since your last visit: '+list(lost)+' lost a matching wheel.',{className:'wrong'}));
  w.last={...last,...Object.fromEntries(Object.entries(now).filter(([,s])=>settled(s)))};
  const show=make('button','Open',{type:'button',onclick:()=>{open(w);$('board').scrollIntoView()}});
  const drop=make('button','Remove',{type:'button',onclick:()=>{const l=saved();l.splice(i,1);store(l);drawSaved()}});
  for(const b of [show,drop])b.setAttribute('aria-label',b.textContent+' '+(w.name||list(names)));
  li.append(text,show,drop);rows.push(li)
 }
 if(watches.length)store(watches);
 $('saved').hidden=!rows.length;$('saved-list').replaceChildren(...rows)
}

let notice;
function say(text){$('done').textContent=text;clearTimeout(notice);notice=setTimeout(()=>$('done').textContent='',6000)}
$('save').onclick=async()=>{
 const all=saved(), w=current(), same=all.findIndex(x=>x.name===w.name&&x.target===w.target&&(w.name||pack(x)===pack(w)));
 if(same<0&&all.length>=MOST)return say('This browser already has '+MOST+' watches. Remove one first.');
 if(same<0)all.unshift(w);else all[same]=w;
 if(!store(all))return say('This browser blocks storage. Copy the link instead.');
 await drawSaved();say(same<0?'Saved in this browser.':'Updated your saved watch.')
};
$('share').onclick=async()=>{
 const link=location.origin+location.pathname+pack(current());
 try{await navigator.clipboard.writeText(link);say('Link copied.')}catch{say('Copy the address from your browser’s address bar.')}
};
$('name').onchange=()=>draw();
$('target').onchange=()=>draw();
$('starters').onclick=e=>{
 const b=e.target.closest('button');
 if(b)open({name:'',target:target(),rules:Object.fromEntries(b.dataset.pick.split(',').filter(Boolean).map(p=>[p,'']))})
};
window.addEventListener('hashchange',()=>{const w=unpack(location.hash);if(w)open(w)});

(async()=>{
 try{data=await get('summary.json')}catch{return}
 for(const li of $('rows').children){
  const name=li.dataset.project, box=li.querySelector('[type=checkbox]');
  const more=make('button','Details',{type:'button',className:'more'});
  more.setAttribute('aria-expanded','false');more.setAttribute('aria-label','Details for '+name);
  more.onclick=()=>toggle(li,li.querySelector('.panel').hidden);
  li.querySelector('.more').replaceWith(more);
  box.hidden=false;box.onchange=()=>{box.checked?watching.add(name):watching.delete(name);draw()};
 }
 $('starters').hidden=$('answer').hidden=false;
 const linked=unpack(location.hash);
 await (linked?open(linked):draw());
 drawSaved()
})();
