import fs from 'node:fs';
// Makes the first account of a fresh Home Assistant and keeps its token.  node onboard.mjs [BASE] [TOKENFILE] [LANGUAGE]
const [B='http://127.0.0.1:18123',T='token.json',LANG='fr']=process.argv.slice(2);
for(let i=0;i<180;i++){try{if((await fetch(B+'/api/onboarding')).ok)break}catch{}await new Promise(r=>setTimeout(r,1000))}
const j=(p,b,t)=>fetch(B+p,{method:'POST',headers:{'content-type':'application/json',...(t?{authorization:'Bearer '+t}:{})},body:JSON.stringify(b)}).then(async r=>{const x=await r.text();try{return JSON.parse(x)}catch{return x}});
const u=await j('/api/onboarding/users',{client_id:B+'/',name:'Test',username:'test',password:'test-reference',language:LANG});
const tok=await fetch(B+'/auth/token',{method:'POST',body:new URLSearchParams({grant_type:'authorization_code',code:u.auth_code,client_id:B+'/'})}).then(r=>r.json());
for(const s of ['core_config','analytics'])console.log(s,JSON.stringify(await j('/api/onboarding/'+s,{},tok.access_token)));
console.log('integration',Object.keys(await j('/api/onboarding/integration',{client_id:B+'/',redirect_uri:B+'/'},tok.access_token)));
fs.writeFileSync(T,JSON.stringify(tok));console.log(Object.keys(tok));
