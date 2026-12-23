// Version rules for the browser. Release results are computed in Python; this only
// decides which stable release a rule selects. Checked against `packaging` in tests.
const RULE=/^(==|>=|<=|>|<)([0-9]{1,6}(?:\.[0-9]{1,6}){0,3})$/;
const STABLE=/^(?:(\d+)!)?(\d+(?:\.\d+)*)(?:\.post(\d+))?$/;
function parts(text){
 const m=STABLE.exec(text);
 if(!m)return null;
 const release=m[2].split('.').map(Number);
 while(release.length>1&&release.at(-1)===0)release.pop();
 return {epoch:Number(m[1]||0),release,post:m[3]===undefined?-1:Number(m[3])}
}
function base(a,b){
 if(a.epoch!==b.epoch)return a.epoch-b.epoch;
 for(let i=0;i<Math.max(a.release.length,b.release.length);i++){
  const d=(a.release[i]||0)-(b.release[i]||0);
  if(d)return d
 }
 return 0
}
const compare=(a,b)=>base(a,b)||a.post-b.post;
function parseRule(text){
 const list=text.trim()?text.split(',').map(x=>x.trim()):[];
 const found=list.map(x=>RULE.exec(x));
 if(text.length>64||list.length>2||found.some(x=>!x))throw new Error('Use a version like ==2.0.1 or a range like >=2,<3');
 const rules=found.map(x=>({op:x[1],at:parts(x[2])}));
 const empty='These limits leave no versions';
 if(rules.some(r=>r.op==='<'&&r.at.release.every(n=>n===0)))throw new Error(empty);
 if(rules.length===2){
  const low=rules.find(r=>r.op[0]==='>'),high=rules.find(r=>r.op[0]==='<');
  if(!low||!high)throw new Error('Use one lower and one upper limit');
  const d=compare(low.at,high.at);
  if(d>0||(d===0&&(low.op==='>'||high.op==='<')))throw new Error(empty);
 }
 return rules
}
function allows(rules,version){
 const v=parts(version);
 return !!v&&rules.every(({op,at})=>{
  const d=compare(v,at);
  if(op==='==')return d===0;
  if(op==='>=')return d>=0;
  if(op==='<=')return d<=0;
  if(op==='<')return d<0;
  return d>0&&!(v.post>=0&&base(v,at)===0)
 })
}
// Rows arrive newest first: [version, {target: [status, file, firstSeen?]}].
function select(rows,target,text){
 const rules=parseRule(text);
 const inRange=rows.filter(([version])=>allows(rules,version));
 const row=inRange.find(([,results])=>results[target][0]!=='withdrawn')||inRange[0];
 if(!row)return {status:'unavailable',version:null,file:null};
 const [status,file,first]=row[1][target];
 return {status,version:row[0],file,first}
}
// Every release from `from` upwards has a wheel. `newest` is the latest release that has one.
function reach(rows,target){
 const live=rows.filter(([,results])=>results[target][0]!=='withdrawn');
 const newest=live.find(([,results])=>results[target][0]==='match');
 let from=null;
 for(const [version,results] of live){if(results[target][0]!=='match')break;from=version}
 return {from,newest:newest?newest[0]:null}
}

// Read requirements.txt, pip freeze, pip list or a dependency array. Nothing leaves the browser.
const LINE=/^([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(\[[^\]]*\])?\s*(.*)$/;
const STANDS_FOR={polars:'polars-runtime-32',pydantic:'pydantic-core'};
function limit(text){
 // Turn a limit into the two-part ranges parseRule accepts, or null when it cannot be kept.
 const out=[];
 for(let part of text.replace(/[()\s]/g,'').split(',').filter(Boolean)){
  part=part.replace(/^===/,'==').replace(/\+[A-Za-z0-9.]+$/,'');
  const near=/^(?:~=(\d+(?:\.\d+)+)|==(\d+(?:\.\d+)*)\.\*)$/.exec(part);
  if(near){
   const up=(near[1]?near[1].split('.').slice(0,-1):near[2].split('.')).map(Number);
   up[up.length-1]++;out.push('>='+(near[1]||near[2]),'<'+up.join('.'))
  }else out.push(part)
 }
 const rule=out.join(',');
 try{parseRule(rule);return rule}catch{return null}
}
function readRequirements(text,known){
 const found={},others=new Set(),loose=new Set(),inside=new Map(),names=new Set(known);
 for(const raw of text.slice(0,4e5).replace(/\\\r?\n/g,' ').split(/\r?\n/)){
  const line=raw.replace(/(^|\s)#.*$/,'').trim();
  const quoted=/^["']/.test(line)||/=\s*\[/.test(line);
  for(const item of quoted?[...line.matchAll(/"([^"]*)"|'([^']*)'/g)].map(m=>m[1]??m[2]):[line]){
   const m=LINE.exec(item.split(';')[0].replace(/\s--?[a-z].*$/,'').trim());
   if(!m||!/^(?:$|@|[(=<>!~]|\d[\w.+!-]*$)/.test(m[3]))continue;
   const asked=m[1].toLowerCase().replace(/[-_.]+/g,'-');
   if(asked==='python')continue;
   const swap=STANDS_FOR[asked]||(asked==='psycopg'&&/binary/.test(m[2]||'')?'psycopg-binary':'');
   const name=names.has(asked)?asked:swap;
   if(!names.has(name)){others.add(asked);continue}
   const wanted=/^\d/.test(m[3])?'=='+m[3]:m[3].startsWith('@')?'':m[3];
   const rule=STANDS_FOR[asked]?'':limit(wanted);
   if(name===STANDS_FOR[asked])inside.set(asked,name);
   if(rule===null)loose.add(name);
   if(!found[name])found[name]=rule||''
  }
 }
 return {found,others:[...others],loose:[...loose],inside:[...inside]}
}
if(typeof module!=='undefined')module.exports={parseRule,allows,select,reach,readRequirements};
