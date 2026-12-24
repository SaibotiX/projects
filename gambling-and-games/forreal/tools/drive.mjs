// node drive.mjs <width> <steps.json> ; steps: [["go",url],["js",code],["shot",file],["wait",ms]]
import {readFileSync,writeFileSync} from 'node:fs';
const [,,width,file]=process.argv;const steps=JSON.parse(readFileSync(file));
let ws;for(let i=0;i<60;i++){try{ws=new WebSocket('ws://127.0.0.1:30455/session');await new Promise((a,b)=>{ws.onopen=a;ws.onerror=b});break}catch{await new Promise(r=>setTimeout(r,500))}}
let id=0;const wait=new Map();ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id!==undefined){const w=wait.get(m.id);m.type==='error'?w[1](new Error(m.error+' '+m.message)):w[0](m.result)}else if(m.method==='log.entryAdded')console.log('LOG',m.params.level,m.params.text)};
const c=(method,params)=>new Promise((a,b)=>{wait.set(++id,[a,b]);ws.send(JSON.stringify({id,method,params}))});
await c('session.new',{capabilities:{}});await c('session.subscribe',{events:['log.entryAdded']});
const {contexts:[{context}]}=await c('browsingContext.getTree',{});
await c('browsingContext.setViewport',{context,viewport:{width:+width,height:width>600?800:844}});
for(const [k,v] of steps){try{
 if(k==='go')await c('browsingContext.navigate',{context,url:v,wait:'complete'});
 if(k==='wait')await new Promise(r=>setTimeout(r,v));
 if(k==='js'){const r=await c('script.evaluate',{expression:v,target:{context},awaitPromise:true,userActivation:true});console.log(r.type==='exception'?'EXC '+r.exceptionDetails.text:JSON.stringify(r.result.value))}
 if(k==='click'){const r=await c('browsingContext.locateNodes',{context,locator:v.startsWith('=')?{type:'innerText',value:v.slice(1),matchType:'full'}:{type:'css',value:v}});
  if(!r.nodes.length){console.log('NOT FOUND',v);continue}
  const el={sharedId:r.nodes.at(-1).sharedId};await c('script.callFunction',{functionDeclaration:'e=>e.scrollIntoView({block:"center"})',arguments:[el],target:{context},awaitPromise:false});
  await c('input.performActions',{context,actions:[{type:'pointer',id:'m',actions:[{type:'pointerMove',x:0,y:0,origin:{type:'element',element:el}},{type:'pointerDown',button:0},{type:'pointerUp',button:0}]}]})}
 if(k==='type')await c('input.performActions',{context,actions:[{type:'key',id:'k',actions:[...v].flatMap(x=>[{type:'keyDown',value:x},{type:'keyUp',value:x}])}]});
 if(k==='shot'){const r=await c('browsingContext.captureScreenshot',{context,origin:'document'});writeFileSync(v,Buffer.from(r.data,'base64'))}
}catch(e){console.log('FAILED',k,v,e.message)}}
await c('session.end',{});process.exit(0);
