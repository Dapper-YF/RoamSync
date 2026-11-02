// Existing real generated answer, SQL history and live Commons resource. No model calls.
import {chromium} from '@playwright/test';
import {readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
const out=resolve('..',process.env.ROAMSYNC_ACCEPTANCE_OUT||'artifacts/thinking-stream-20261102'),base=process.env.ROAMSYNC_ACCEPTANCE_URL||'http://127.0.0.1:17411';
const saved=JSON.parse(await readFile(resolve(out,process.env.ROAMSYNC_MEDIA_FIXTURE||'simple-private.json'),'utf8'));
const turn=saved.messages.at(-1);
const settings=await readFile(resolve('../.env'),'utf8');
const proxy=settings.split(/\r?\n/).find(l=>l.startsWith('CONTAINER_HTTPS_PROXY='))?.split('=').slice(1).join('=').trim().replace(/^['"]|['"]$/g,'').replace('host.docker.internal','127.0.0.1');
const browser=await chromium.launch({channel:'msedge',headless:true,...(proxy?{proxy:{server:proxy,bypass:'127.0.0.1,localhost'}}:{})});
const report={};
try {
 const context=await browser.newContext({viewport:{width:1440,height:1000}}),page=await context.newPage();
 await context.addInitScript(({sid,topic})=>{localStorage.setItem('roamsync.assistant.session.global',sid);localStorage.setItem('roamsync.discovery.topic',topic);},{sid:saved.id,topic:turn.context.topic_id});
 await page.goto(base+'/assistant');
 const answer=page.locator(`[data-message-id="${turn.id}"] .assistant-answer-content`);
 await answer.waitFor();
 const photo=answer.locator('.assistant-inline-photo img');
 await photo.waitFor({state:'attached'});
 await page.waitForFunction(()=>[...document.querySelectorAll('.assistant-inline-photo img')].every(i=>i.complete&&i.naturalWidth>0),{},{timeout:35000});
 report.loaded=await photo.evaluate(img=>({url:img.src,width:img.naturalWidth,height:img.naturalHeight}));
 const prose='.assistant-answer-block > p:not(.assistant-media-status)';
 report.textBefore=await answer.locator(prose).allTextContents();
 if(!report.textBefore.length)throw new Error('No readable prose captured');
 report.credits=await answer.locator('.assistant-photo-credit').textContent();
 report.placement=turn.presentation.inserts.filter(i=>i.type==='image');
 report.source=Object.values(turn.presentation.resources).filter(r=>r.file_id).map(r=>({file_id:r.file_id,sha1:r.sha1,source_url:r.source_url,license_url:r.license_url,attribution:r.attribution}));
 await page.screenshot({path:resolve(out,'media-history-loaded.png')});
 await page.reload();await answer.waitFor();
 await page.waitForFunction(()=>[...document.querySelectorAll('.assistant-inline-photo img')].some(i=>i.complete&&i.naturalWidth>0),{},{timeout:35000});
 report.refreshTextSame=JSON.stringify(report.textBefore)===JSON.stringify(await answer.locator(prose).allTextContents());
 // Explicitly fail the optional image, with the exact same persisted prose.
 await context.route('https://**.wikimedia.org/**',route=>route.abort('failed'));
 await page.reload();await answer.waitFor();
 await page.waitForFunction(()=>!document.querySelector('.assistant-inline-photo'),{},{timeout:10000});
 report.failedImageTextSame=JSON.stringify(report.textBefore)===JSON.stringify(await answer.locator(prose).allTextContents());
 report.failedImageBodyPresent=(await answer.innerText()).trim().length>0;
 await page.screenshot({path:resolve(out,'media-history-failed.png')});
 await context.close();
} catch(e) {report.error=e.stack;process.exitCode=1;}
finally {await browser.close();await writeFile(resolve(out,'media-history.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report));}
