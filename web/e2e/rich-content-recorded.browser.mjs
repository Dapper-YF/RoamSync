// Standalone headless browser, no user profile/desktop. Recorded actual model
// sessions are HTTP fixtures, not a claim of live API/SQL acceptance.
import {chromium} from '@playwright/test';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {resolve} from 'node:path';
import {createServer} from 'node:http';
const root=resolve('..'),out=resolve(root,'artifacts/rich-content-final-20261031');await mkdir(out,{recursive:true});
const server=createServer(async(req,res)=>{try{let p=(req.url||'/').split('?')[0];if(!p.startsWith('/assets/'))p='/index.html';const data=await readFile(resolve('dist','.'+p));res.setHeader('Content-Type',p.endsWith('.js')?'text/javascript':p.endsWith('.css')?'text/css':'text/html');res.end(data);}catch{res.statusCode=404;res.end();}}).listen(17401,'127.0.0.1');
const browser=await chromium.launch({channel:'msedge',headless:true});
const report={level:'actual app UI; recorded real messages via HTTP fixtures; real external images/maps',cases:[],errors:[]};
try{
for(const name of ['destination-recheck','map-recheck','feelings-first','food-first','candidate-consultation','post-publication-answer']){
 const session=JSON.parse(await readFile(resolve(out,name+'.json'),'utf8'));
 const context=await browser.newContext({viewport:{width:1440,height:1000}});
 const page=await context.newPage();let apiRequests=[];
 page.on('pageerror',e=>report.errors.push(e.message));
 await context.addInitScript(({sid,topic})=>{localStorage.setItem('roamsync.assistant.session.global',sid);localStorage.setItem('roamsync.discovery.topic',topic);},{sid:session.id,topic:session.messages.at(-1).context.topic_id});
 await page.route('**/api/**',async route=>{const url=route.request().url();apiRequests.push({url,method:route.request().method()});
  let value=url.includes('/assistant/sessions')?session:url.includes('/preferences')?{}:url.includes('/trips')?[]:{items:[]};
  if(url.endsWith('/assistant/sessions')&&route.request().method()==='GET')value={items:[],total:0};
  await route.fulfill({json:value});
 });
 await page.goto('http://127.0.0.1:17401/assistant');
 await page.screenshot({path:resolve(out,name+'-initial.png'),fullPage:true});
 await writeFile(resolve(out,name+'-initial.json'),JSON.stringify({text:await page.locator('body').innerText(),apiRequests},null,2));
 await page.locator('.assistant-answer-content').waitFor({timeout:30000});
 await page.waitForFunction(()=>[...document.querySelectorAll('.assistant-inline-photo img')].every(i=>i.complete),null,{timeout:30000}).catch(()=>{});
 if(name==='map-recheck'){await page.locator('.assistant-place-map').scrollIntoViewIfNeeded();await page.waitForTimeout(8000);}
 for(const details of await page.locator('.assistant-photo-credit').all())await details.locator('summary').click();
 const snapshot=()=>page.evaluate(()=>({text:[...document.querySelectorAll('.assistant-answer-block p,.assistant-answer-block h3,.assistant-answer-block li,.assistant-answer-block td')].map(x=>x.textContent),images:[...document.querySelectorAll('.assistant-inline-photo img')].map(i=>({url:i.src,loaded:i.complete&&i.naturalWidth>0,alt:i.alt,rect:i.getBoundingClientRect().toJSON()})),map:{count:document.querySelectorAll('.assistant-place-map').length,canvas:document.querySelectorAll('.assistant-place-map canvas,.assistant-place-map .amap-maps').length,text:document.querySelector('.assistant-place-map')?.innerText},cards:document.querySelectorAll('.travel-assistant-suggestions > *').length,overflow:document.documentElement.scrollWidth>innerWidth}));
 const before=await snapshot();await page.screenshot({path:resolve(out,name+'-desktop.png'),fullPage:true});
 await page.reload();await page.locator('.assistant-answer-content').waitFor();await page.waitForFunction(()=>[...document.querySelectorAll('.assistant-inline-photo img')].every(i=>i.complete),null,{timeout:30000}).catch(()=>{});
 if(name==='map-recheck'){await page.locator('.assistant-place-map').scrollIntoViewIfNeeded();await page.waitForTimeout(8000);}
 const refreshed=await snapshot();
 await page.setViewportSize({width:390,height:844});
 if(before.images.length){await page.locator('.assistant-inline-photo img').first().scrollIntoViewIfNeeded();await page.locator('.assistant-photo-credit summary').first().click();}
 if(name==='map-recheck')await page.locator('.assistant-place-map').scrollIntoViewIfNeeded();
 await page.screenshot({path:resolve(out,name+'-mobile.png'),fullPage:true});const mobile=await snapshot();
 let failed;
 if(before.images.length){await page.route('https://*.wikimedia.org/**',route=>route.abort());await page.reload();await page.locator('.assistant-answer-content').waitFor();await page.waitForTimeout(1200);failed=await snapshot();await page.screenshot({path:resolve(out,name+'-failed.png'),fullPage:true});}
 report.cases.push({name,before,refreshed,mobile,failed,apiRequests});
 await context.close();
}
}catch(e){report.errors.push(e.stack);}finally{await writeFile(resolve(out,'browser-report.json'),JSON.stringify(report,null,2));await browser.close();server.close();}
console.log(JSON.stringify(report,null,2));
