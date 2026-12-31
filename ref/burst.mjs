// Loads the interface N times in clean browsers and reports every request that failed.
import {chromium} from 'playwright-core'; const [B,N=6]=process.argv.slice(2), b=await chromium.launch({channel:'chrome'}), bad=[];
await Promise.all([...Array(+N)].map(async(_,i)=>{const c=await b.newContext({serviceWorkers:'block'}),p=await c.newPage(); p.on('requestfailed',r=>bad.push([i,r.failure().errorText,r.url().slice(B.length)].join(' ')));p.on('pageerror',e=>bad.push(i+' '+String(e).slice(0,160)));
 await p.goto(B+'/'); await p.locator('input[name=username]').fill('test',{timeout:40000}); await p.locator('input[name=password]').fill('test-reference'); await p.keyboard.press('Enter'); await p.locator('maison-materiel').waitFor({timeout:40000}).catch(()=>bad.push(i+' no card'));await p.waitForTimeout(1500)}));
await b.close(); console.log(B,bad.length,bad.slice(0,14));
