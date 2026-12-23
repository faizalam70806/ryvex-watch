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
