// One actual UI-submitted photo request on official3000, isolated headless profile.
// No Trip/candidate generation, adoption or modification, no user desktop control.
import {chromium} from '@playwright/test';
import {readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
const out=resolve('../artifacts/media-delivery-20261101');
const settings=await readFile(resolve('../.env'),'utf8');
const proxy=settings.split(/\r?\n/).find(l=>l.startsWith('CONTAINER_HTTPS_PROXY='))?.split('=').slice(1).join('=').trim().replace(/^['"]|['"]$/g,'').replace('host.docker.internal','127.0.0.1');
const browser=await chromium.launch({channel:'msedge',headless:true,...(proxy?{proxy:{server:proxy,bypass:'127.0.0.1,localhost'}}:{})});
const context=await browser.newContext({viewport:{width:1440,height:1000}}),page=await context.newPage();
const began=Date.now();
const report={level:'official3000 actual UI submission, live model/network, SQL restoration and browser',errors:[],network:[]};
page.on('request',r=>{if(r.url().includes('wikimedia.org'))report.network.push({phase:'request',elapsedMs:Date.now()-began,url:r.url()});});
page.on('requestfailed',r=>{if(r.url().includes('wikimedia.org'))report.network.push({phase:'failed',elapsedMs:Date.now()-began,url:r.url(),error:r.failure()?.errorText});});
page.on('pageerror',e=>report.errors.push(e.message));
page.on('response',r=>{if(r.url().includes('wikimedia.org'))report.network.push({phase:'response',elapsedMs:Date.now()-began,url:r.url(),status:r.status()});});
try{
 await page.goto('http://127.0.0.1:3000/assistant');
 await page.waitForFunction(()=>!document.querySelector('textarea[placeholder]')?.disabled);
 const created=page.waitForResponse(r=>r.url().endsWith('/assistant/sessions')&&r.request().postData()?.includes('new_session'));
 await page.getByRole('button',{name:'新对话',exact:true}).click();
 const initial=await(await created).json();
 const question='苏州艺圃的照片有吗，给我看看。';
 await page.getByRole('textbox',{name:'告诉助手你的旅行想法'}).fill(question);
 await page.waitForFunction(()=>!document.querySelector('button[aria-label="发送消息"]')?.disabled);
 await page.getByRole('button',{name:'发送消息',exact:true}).click();
 let session;
 for(let n=0;n<80;n++){
  session=await(await context.request.get('http://127.0.0.1:3000/api/v1/assistant/sessions/'+initial.id)).json();
  if(session.messages?.at(-1)?.user===question&&session.messages.at(-1).presentation)break;
  await page.waitForTimeout(1000);
 }
 await writeFile(resolve(out,'production-yipu.json'),JSON.stringify(session,null,2));
 const last=session.messages?.at(-1);if(last?.user!==question)throw Error('No persisted reply');
 const delivery=last.presentation?.image_delivery;report.sessionId=session.id;report.messageId=last.id;report.serverDelivery=delivery;
 if(!delivery?.requested||!delivery.lookup_started)throw Error('Explicit photo request did not start discovery');
 if(/界面|实际显示为准|无法生成|图片应该已经显示/.test(last.assistant))throw Error('Model delivery guess leaked');
 const answer=page.locator(`[data-message-id="${last.id}"] .assistant-answer-content`);await answer.waitFor({timeout:30000});
 await page.waitForFunction(id=>{const el=document.querySelector(`[data-message-id="${id}"] .assistant-answer-content`);const images=[...el?.querySelectorAll('.assistant-inline-photo img')||[]];return images.length?images.every(i=>i.complete):!!el?.querySelector('.assistant-media-status')?.textContent.includes('未能加载');},last.id,{timeout:45000}).catch(()=>{});
 const capture=()=>answer.evaluate(el=>({text:[...el.querySelectorAll('.assistant-answer-block')].map(b=>[...b.children].filter(c=>!c.matches('figure,.assistant-media-status')).map(c=>c.textContent).join('\n')),feedback:[...el.querySelectorAll('.assistant-media-status')].map(x=>x.textContent),
  images:[...el.querySelectorAll('figure img')].map(i=>({url:i.src,loaded:i.complete&&i.naturalWidth>0,width:i.getBoundingClientRect().width,float:getComputedStyle(i.closest('figure')).float})),overflow:document.documentElement.scrollWidth>innerWidth}));
 report.before=await capture();
 if(delivery.admitted_count&&!report.before.images.some(i=>i.loaded))throw Error('Admitted photo did not load in actual official chat');
 if(!delivery.admitted_count&&!report.before.feedback.length)throw Error('Missing honest no-photo feedback');
 const credit=answer.locator('summary[aria-label="图片来源与许可"]').first();if(await credit.count())await credit.click();
 await answer.screenshot({path:resolve(out,'production-yipu-desktop.png')});await page.screenshot({path:resolve(out,'production-yipu-page.png')});
 await page.reload();await answer.waitFor();
 await page.waitForFunction(id=>{const el=document.querySelector(`[data-message-id="${id}"] .assistant-answer-content`);const images=[...el?.querySelectorAll('.assistant-inline-photo img')||[]];return images.length?images.every(i=>i.complete):!!el?.querySelector('.assistant-media-status')?.textContent.includes('未能加载');},last.id,{timeout:45000}).catch(()=>{});
 report.after=await capture();
 const restored=await(await context.request.get('http://127.0.0.1:3000/api/v1/assistant/sessions/'+session.id)).json();
 report.storedPresentationMatches=JSON.stringify(restored.messages.find(m=>m.id===last.id).presentation)===JSON.stringify(last.presentation);
 if(JSON.stringify(report.before.text)!==JSON.stringify(report.after.text)||!report.storedPresentationMatches)throw Error('Refresh changed text/presentation');
 await page.setViewportSize({width:390,height:844});
 const photo=answer.locator('figure img').first();if(await photo.count())await photo.scrollIntoViewIfNeeded();
 report.mobile=await capture();await page.screenshot({path:resolve(out,'production-yipu-mobile.png')});
 if(report.mobile.overflow)throw Error('Mobile overflow');
 if(delivery.admitted_count){
  await context.route(/https:\/\/(?:upload|thumb)\.wikimedia\.org\//,r=>r.abort('failed'));
  await page.reload();await answer.waitFor();await answer.locator('.assistant-inline-photo').waitFor({state:'detached',timeout:15000});
  report.loadFailure=await capture();
  if(!report.loadFailure.feedback.some(t=>t.includes('照片未能加载'))||JSON.stringify(report.loadFailure.text)!==JSON.stringify(report.before.text))throw Error('Browser failure feedback/body mismatch');
  await page.screenshot({path:resolve(out,'production-yipu-load-failure.png')});
 }
}catch(e){report.errors.push(e.stack);await page.screenshot({path:resolve(out,'production-failure.png')}).catch(()=>{});}finally{await writeFile(resolve(out,'production-report.json'),JSON.stringify(report,null,2));await browser.close();}
console.log(JSON.stringify(report,null,2));if(report.errors.length)process.exitCode=1;
