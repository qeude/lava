// Prints the states whose name matches. Usage: node states.mjs BASE USER PASS REGEXP
const [B,U,P,R]=process.argv.slice(2), post=async(u,x)=>(await fetch(B+u,{method:'POST',body:x instanceof URLSearchParams?x:JSON.stringify(x)})).json();
const f=await post('/auth/login_flow',{client_id:B+'/',handler:['homeassistant',null],redirect_uri:B+'/'}), r=await post('/auth/login_flow/'+f.flow_id,{client_id:B+'/',username:U,password:P});
const {access_token}=await post('/auth/token',new URLSearchParams({grant_type:'authorization_code',code:r.result,client_id:B+'/'}));
for(const s of await (await fetch(B+'/api/states',{headers:{Authorization:'Bearer '+access_token}})).json()) if(new RegExp(R).test(s.entity_id)) console.log(s.entity_id,s.state,JSON.stringify(s.attributes));
