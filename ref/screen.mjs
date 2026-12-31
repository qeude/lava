// The house's own screen, photographed in the official interface at a fixed time. Usage: node screen.mjs BASE OUT USER PASS [light|dark]
import {chromium} from 'playwright-core'; import fs from 'node:fs';
const [B,OUT,U,P,scheme='dark']=process.argv.slice(2), errs=[], b=await chromium.launch({channel:'chrome'});
await Promise.all([['phone',393,852],['tall',393,2600],['desk',1440,900]].map(async([n,width,height])=>{
  const c=await b.newContext({viewport:{width,height},deviceScaleFactor:n=='desk'?1:2,locale:'fr-FR',timezoneId:'Europe/Paris',colorScheme:scheme,serviceWorkers:'block'}), p=await c.newPage();
  p.on('pageerror',e=>errs.push(n+' '+String(e).slice(0,200))); p.on('response',r=>{if(r.status()>=400)errs.push(n+' '+r.status()+' '+r.url())});
  await p.clock.setFixedTime(new Date(process.env.AT||Date.now()));
  await p.goto(B+'/'); await p.locator('input[name=username]').fill(U,{timeout:30000}); await p.locator('input[name=password]').fill(P); await p.keyboard.press('Enter');
  await p.locator('maison-materiel').waitFor({timeout:30000}).catch(e=>errs.push(n+' no card')); await p.waitForTimeout(6000);
  await p.screenshot({path:`${OUT}-${n}.png`,animations:'disabled'});
  await p.locator('maison-materiel').screenshot({path:`${OUT}-${n}-card.png`,animations:'disabled'});
  fs.writeFileSync(`${OUT}-${n}.txt`,await p.evaluate(()=>{const out=[];const w=r=>{for(const e of r.childNodes){if(e.nodeType==3&&e.data.trim())out.push(e.data.trim());else if(e.nodeType==1&&!/^(STYLE|SCRIPT)$/.test(e.tagName)){if(e.shadowRoot)w(e.shadowRoot);w(e)}}};w(document.body);return out.join('\n')}));
  await c.close()}));
await b.close(); console.log(B,'errors',[...new Set(errs)]);
