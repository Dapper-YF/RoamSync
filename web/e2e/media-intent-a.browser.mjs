// Isolated headless profile, real API/SQL message restoration, no desktop control.
import {chromium} from '@playwright/test';
import {readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
const out=resolve('../artifacts/media-intent-a-20261101');
const base=process.env.MEDIA_A_BROWSER_BASE||'http://127.0.0.1:17401';
if(!['http://127.0.0.1:17401','http://127.0.0.1:3000'].includes(base))throw Error('local acceptance only');
const settings=await readFile(resolve('../.env'),'utf8');
const proxy=settings.split(/\r?\n/).find(l=>l.startsWith('CONTAINER_HTTPS_PROXY='))?.split('=').slice(1).join('=').trim().replace(/^['"]|['"]$/g,'').replace('host.docker.internal','127.0.0.1');
const browser=await chromium.launch({channel:'msedge',headless:true,...(proxy?{proxy:{server:proxy,bypass:'127.0.0.1,localhost'}}:{})});
const report={base,level:'actual chat page, stored SQL presentation, live Commons image loading; existing configured test-browser proxy',cases:[],errors:[]};
try{
 for(const name of (process.env.MEDIA_A_CASES||'yuanxiang,quanzhou-candidate,quanzhou-fresh,mood,completed').split(',')){
  const saved=JSON.parse(await readFile(resolve(out,name+'.json'),'utf8'));
  const last=saved.messages.at(-1);
  const context=await browser.newContext({viewport:{width:1440,height:1000}});
  await context.addInitScript(({id,topic})=>{localStorage.setItem('roamsync.assistant.session.global',id);localStorage.setItem('roamsync.discovery.topic',topic);},{id:saved.id,topic:last.context.topic_id});
  const page=await context.newPage(),network=[],warnings=[],sessions=[];
  page.on('console',m=>{if(m.text().includes('browser_resource_load_failed'))warnings.push(m.text());});
  page.on('pageerror',e=>report.errors.push(name+': '+e.message));
  page.on('response',async r=>{
   if(r.url().includes('wikimedia.org'))network.push({status:r.status(),url:r.url()});
   if(r.url().includes('/assistant/sessions')&&r.status()===200){try{const s=await r.json();if(s.messages)sessions.push(s);}catch{}}
  });
  page.on('requestfailed',r=>{if(r.url().includes('wikimedia.org'))network.push({error:r.failure()?.errorText,url:r.url()});});
  await page.goto(base+'/assistant');const answer=page.locator('.assistant-answer-content').last();await answer.waitFor();
  await page.waitForFunction(prefix=>document.body.textContent.includes(prefix),last.assistant.slice(0,30),{timeout:20000});
  await page.waitForFunction(()=>[...document.querySelectorAll('.assistant-inline-photo img')].every(i=>i.complete),null,{timeout:30000}).catch(()=>{});
  const snapshot=()=>answer.evaluate(el=>({body:[...el.querySelectorAll('.assistant-answer-block')].map(b=>[...b.children].filter(c=>!c.matches('figure,.assistant-answer-map')).map(c=>c.textContent).join('\n')),
   images:[...el.querySelectorAll('.assistant-inline-photo img')].map(i=>({src:i.src,loaded:i.complete&&i.naturalWidth>0,float:getComputedStyle(i.closest('figure')).float,width:i.getBoundingClientRect().width,block:i.closest('.assistant-answer-block').textContent,credit:i.closest('figure').textContent})),
   figureCount:el.querySelectorAll('figure').length,maps:el.querySelectorAll('.assistant-answer-map').length,overflow:document.documentElement.scrollWidth>innerWidth}));
  const before=await snapshot();
  if(name==='yuanxiang'&&!before.images.some(i=>i.loaded)){
   await page.screenshot({path:resolve(out,'browser-load-failure-debug.png'),fullPage:true});
   await writeFile(resolve(out,'browser-load-failure-debug.json'),JSON.stringify({before,network,warnings,restoredIds:sessions.map(s=>s.id)},null,2));
   throw Error('Yuanxiang photo did not load in actual chat');
  }
  if(name==='mood'&&(before.images.length||before.maps||await page.locator('.travel-assistant-suggestions>*').count()))throw Error('Mood has unwanted media/suggestions');
  const credit=answer.locator('summary[aria-label="图片来源与许可"]').first();if(await credit.count())await credit.click();
  await answer.screenshot({path:resolve(out,name+'-chat-desktop.png')});
  await page.screenshot({path:resolve(out,name+'-page-desktop.png')});
  await page.reload();await answer.waitFor();
  await page.waitForFunction(()=>[...document.querySelectorAll('.assistant-inline-photo img')].every(i=>i.complete),null,{timeout:30000}).catch(()=>{});
  const after=await snapshot();
  const restored=sessions.at(-1)?.messages.find(m=>m.id===last.id);
  if(JSON.stringify(restored?.presentation)!==JSON.stringify(last.presentation))throw Error(name+': stored presentation changed');
  if(JSON.stringify(before.body)!==JSON.stringify(after.body))throw Error(name+': body changed after reload');
  await page.setViewportSize({width:390,height:844});
  const mobile=await snapshot();if(mobile.overflow)throw Error(name+': mobile overflow');
  await answer.screenshot({path:resolve(out,name+'-chat-mobile.png')});
  if(await answer.locator('.assistant-inline-photo img').count())await answer.locator('.assistant-inline-photo img').first().scrollIntoViewIfNeeded();
  await page.screenshot({path:resolve(out,name+'-page-mobile.png')});
  let failure;
  if(name==='yuanxiang'){
   await context.route(/https:\/\/(?:upload|thumb)\.wikimedia\.org\//,r=>r.abort('failed'));
   await page.reload();await answer.waitFor();
   await page.waitForFunction(()=>document.querySelectorAll('.assistant-inline-photo').length===0,null,{timeout:10000});
   failure=await snapshot();
   if(JSON.stringify(before.body)!==JSON.stringify(failure.body)||failure.figureCount||!warnings.length)throw Error('Image failure did not isolate/log correctly');
   await answer.screenshot({path:resolve(out,name+'-load-failure.png')});
  }
  report.cases.push({name,messageId:last.id,before,after,mobile,failure,network,warnings,storedPresentationMatches:true});
  await context.close();
 }
}catch(e){report.errors.push(e.stack);}finally{await writeFile(resolve(out,base.endsWith('3000')?'production-browser-report.json':'browser-report.json'),JSON.stringify(report,null,2));await browser.close();}
console.log(JSON.stringify({base,cases:report.cases.map(c=>({name:c.name,images:c.before.images.length,loaded:c.before.images.every(i=>i.loaded),refresh:true,mobile:!c.mobile.overflow})),errors:report.errors},null,2));
if(report.errors.length)process.exitCode=1;
