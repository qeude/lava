// Usage: node record.mjs BASE OUT USER PASS : drives the official interface and logs what crosses the wire.
import {chromium} from 'playwright-core'; import fs from 'node:fs';
const [B,OUT,U,P]=process.argv.slice(2); const log=[],http=[],errs=[];
const b=await chromium.launch({channel:'chrome'}); const c=await b.newContext({viewport:{width:393,height:852},locale:'fr-FR',serviceWorkers:process.env.SW||'block'}); const p=await c.newPage();
p.on('websocket',w=>{w.on('framesent',f=>log.push(['>',f.payload]));w.on('framereceived',f=>log.push(['<',f.payload]))});
p.on('response',async r=>{const u=new URL(r.url());if(u.origin!==B)return;const e={m:r.request().method(),u:u.pathname+u.search,s:r.status(),t:r.headers()['content-type'],enc:r.headers()['content-encoding'],cc:r.headers()['cache-control'],q:r.request().postData()};if(/^\/(auth|api|manifest)/.test(u.pathname))try{e.b=(await r.text()).slice(0,3000)}catch{}http.push(e)});
p.on('pageerror',e=>errs.push(String(e).slice(0,300)));p.on('console',m=>{if(m.type()==='error')errs.push(m.text().slice(0,300))});
try{
await p.goto(B+'/'); await p.locator('input[name=username]').fill(U,{timeout:20000}); await p.locator('input[name=password]').fill(P); await p.keyboard.press('Enter');
await p.waitForURL(/lovelace|home|auth_callback|\/$/,{timeout:20000}); await p.waitForTimeout(7000); await p.screenshot({path:OUT+'-1.png'});
if(process.env.LAMP){await p.locator('hui-tile-card').first().locator('ha-tile-icon').click({timeout:8000}).catch(e=>errs.push('LAMP '+String(e).slice(0,300)));await p.waitForTimeout(1500);await p.screenshot({path:OUT+'-2.png'})}
}catch(e){errs.push('FLOW '+String(e).slice(0,500));await p.screenshot({path:OUT+'-err.png'})}
fs.writeFileSync(OUT+'.json',JSON.stringify({url:p.url(),log,http,errs},null,1)); await b.close();
console.log(p.url(),'frames',log.length,'http',http.length,'errors',errs.slice(0,8));
