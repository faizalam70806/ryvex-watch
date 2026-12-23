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
if(typeof module!=='undefined')module.exports={parseRule,allows,select};
