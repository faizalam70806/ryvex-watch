'use strict';
// Relative times keep the page honest when a scheduled check is late.
const STALE_AFTER=43200;
function ago(seconds){
 const now=Date.now()/1000-seconds;
 if(now<90)return 'just now';
 const [n,unit]=now<5400?[now/60,'minute']:now<129600?[now/3600,'hour']:[now/86400,'day'];
 const whole=Math.round(n);
 return whole+' '+unit+(whole===1?'':'s')+' ago'
}
for(const el of document.querySelectorAll('[data-ago]')){
 el.title=el.textContent;
 el.textContent=ago(Number(el.dataset.ago))
}
for(const el of document.querySelectorAll('.state[data-checked]'))
 if(Date.now()/1000-Number(el.dataset.checked)>=STALE_AFTER){el.className='state stale';el.textContent='Out of date'}

// One short message at a time, with an optional way back.
let toastTimer;
function toast(text,label,run){
 const box=document.getElementById('toast'),line=document.createElement('span');
 line.textContent=text;box.replaceChildren(line);
 if(label){
  const b=document.createElement('button');
  b.type='button';b.textContent=label;b.onclick=()=>{hush();run()};box.append(b)
 }
 box.classList.add('on');clearTimeout(toastTimer);toastTimer=setTimeout(hush,label?8000:3500)
}
function hush(){document.getElementById('toast').classList.remove('on')}
async function copy(text,said){
 try{await navigator.clipboard.writeText(text);toast(said);return true}
 catch{toast('This browser blocked copying.');return false}
}
for(const b of document.querySelectorAll('[data-copy]')){b.hidden=false;b.onclick=()=>copy(b.dataset.copy,'Copied: '+b.dataset.copy)}
