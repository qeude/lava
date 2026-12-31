// Signs in like the iOS app, with PKCE. Usage: node login.mjs BASE USER PASS TOKENFILE
import fs from 'node:fs'; import {createHash,randomBytes} from 'node:crypto'; const [B,U,P,T]=process.argv.slice(2);
const c='https://home-assistant.io/iOS',v=randomBytes(48).toString('base64url'),j=(u,b)=>fetch(B+u,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(b)}).then(r=>r.json());
const bad=await j('/auth/login_flow',{client_id:c,handler:['homeassistant',null],redirect_uri:'https://evil.example/x'}); 
const f=await j('/auth/login_flow',{client_id:c,handler:['homeassistant',null],redirect_uri:'homeassistant://auth-callback',code_challenge:createHash('sha256').update(v).digest('base64url'),code_challenge_method:'S256'});
const w=await j('/auth/login_flow/'+f.flow_id,{client_id:c,username:U,password:'wrong-password'});
const r=await j('/auth/login_flow/'+f.flow_id,{client_id:c,username:U,password:P});
const tok=x=>fetch(B+'/auth/token',{method:'POST',body:new URLSearchParams({grant_type:'authorization_code',code:r.result,client_id:c,...x})}).then(async r=>[r.status,await r.json()]);
const t=await tok({code_verifier:v}); const again=await tok({code_verifier:v});
console.log('evil redirect:',JSON.stringify(bad),'| wrong password:',JSON.stringify(w.errors),'| type:',r.type,'| token:',t[0],Object.keys(t[1]).join(),'| code reused:',again[0]);
fs.writeFileSync(T,JSON.stringify(t[1]));
