// Real HTTP API/SQL reads, isolated headless profile; no user desktop control.
import {chromium} from '@playwright/test';
import {readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
const out=resolve('../artifacts/rich-content-release-20261031');
const base=process.env.RICH_BROWSER_BASE||'http://127.0.0.1:17401';
if(!['http://127.0.0.1:17401','http://127.0.0.1:3000'].includes(base))throw Error('local only');
const browser=await chromium.launch({channel:'msedge',headless:true});
const report={base,level:'real API/SQL history restoration; external image/map requests; no HTTP fixtures',cases:[],errors:[]};
try{
 for(const name of ['destination','map','food','mood','candidate-consult','candidate-publish']){
  const saved=JSON.parse(await readFile(resolve(out,name+'.json'),'utf8'));
  const context=await browser.newContext({viewport:{width:1440,height:1000}});const page=await context.newPage();
  page.on('pageerror',e=>report.errors.push(e.message));
  await context.addInitScript(({sid,topic})=>{localStorage.setItem('roamsync.assistant.session.global',sid);localStorage.setItem('roamsync.discovery.topic',topic);},{sid:saved.id,topic:saved.messages.at(-1).context.topic_id});
  const responses=[];page.on('response',async r=>{if(r.url().includes('/assistant/sessions')&&r.status()===200){try{responses.push(await r.json());}catch{}}});
  await page.goto(base+'/assistant');await page.locator('.assistant-answer-content').last().waitFor();
  if(name==='map'){await page.locator('.assistant-place-map').scrollIntoViewIfNeeded();await page.waitForTimeout(6500);}
  await page.waitForFunction(()=>[...document.querySelectorAll('.assistant-inline-photo img')].every(i=>i.complete),null,{timeout:25000}).catch(()=>{});
  const snapshot=()=>page.evaluate(()=>({body:[...document.querySelectorAll('.assistant-answer-block')].map(x=>[...x.children].filter(c=>!c.matches('figure,.assistant-answer-map')).map(c=>c.textContent).join('\n')),images:[...document.querySelectorAll('.assistant-inline-photo img')].map(i=>({src:i.src,loaded:i.complete&&i.naturalWidth>0,float:getComputedStyle(i.closest('figure')).float,width:i.getBoundingClientRect().width})),mapLayers:document.querySelectorAll('.assistant-place-map .amap-maps').length,cardButtons:document.querySelectorAll('.travel-assistant-suggestions>*').length,overflow:document.documentElement.scrollWidth>innerWidth}));
  const before=await snapshot();await page.screenshot({path:resolve(out,name+'-sql-desktop.png'),fullPage:true});
  await page.reload();await page.locator('.assistant-answer-content').last().waitFor();const after=await snapshot();
  const api=responses.filter(s=>Array.isArray(s.messages));if(!api.length)throw Error('No actual session response');
  const latest=api.at(-1);const original=latest.messages.find(m=>m.id===saved.messages.at(-1).id);
  if(JSON.stringify(original.presentation)!==JSON.stringify(saved.messages.at(-1).presentation))throw Error(name+': SQL presentation mismatch');
  if(JSON.stringify(before.body)!==JSON.stringify(after.body))throw Error(name+': reload body mismatch');
  await page.setViewportSize({width:390,height:844});if(await page.locator('.assistant-inline-photo img').count())await page.locator('.assistant-inline-photo img').first().scrollIntoViewIfNeeded();
  const mobile=await snapshot();await page.screenshot({path:resolve(out,name+'-sql-mobile.png'),fullPage:true});
  if(mobile.overflow)throw Error(name+': mobile overflow');
  report.cases.push({name,before,after,mobile,sqlMessageId:original.id,candidateVersion:latest.candidate?.draft_version,sqlPresentationMatches:true});await context.close();
 }
}catch(e){report.errors.push(e.stack);}finally{await writeFile(resolve(out,'sql-browser-report.json'),JSON.stringify(report,null,2));await browser.close();}
console.log(JSON.stringify(report,null,2));if(report.errors.length)process.exitCode=1;
