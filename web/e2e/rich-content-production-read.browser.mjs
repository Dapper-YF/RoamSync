// Read the already completed production chat; no new model call or chat write.
import {chromium} from '@playwright/test';
import {readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
const out=resolve('../artifacts/rich-content-release-20261031');const s=JSON.parse(await readFile(resolve(out,'production-chat.json'),'utf8'));
const settings=await readFile(resolve('../.env'),'utf8');
const configuredProxy=settings.split(/\r?\n/).find(l=>l.startsWith('CONTAINER_HTTPS_PROXY='))?.split('=').slice(1).join('=').trim().replace(/^['"]|['"]$/g,'').replace('host.docker.internal','127.0.0.1');
const browser=await chromium.launch({channel:'msedge',headless:true,...(configuredProxy?{proxy:{server:configuredProxy,bypass:'127.0.0.1,localhost'}}:{})});const context=await browser.newContext({viewport:{width:1440,height:1000}});
await context.addInitScript(({id,topic})=>{localStorage.setItem('roamsync.assistant.session.global',id);localStorage.setItem('roamsync.discovery.topic',topic);},{id:s.id,topic:s.messages.at(-1).context.topic_id});
const page=await context.newPage();const network=[];page.on('requestfailed',r=>network.push({url:r.url(),error:r.failure()?.errorText}));page.on('response',r=>{if(r.url().includes('wikimedia'))network.push({url:r.url(),status:r.status()});});
await page.goto('http://127.0.0.1:3000/assistant');await page.locator('.assistant-answer-content').waitFor();
await page.waitForFunction(()=>[...document.querySelectorAll('.assistant-inline-photo img')].some(i=>i.complete&&i.naturalWidth>0),null,{timeout:30000}).catch(()=>{});
const snap=()=>page.evaluate(()=>({body:[...document.querySelectorAll('.assistant-answer-block')].map(x=>[...x.children].filter(c=>!c.matches('figure,.assistant-answer-map')).map(c=>c.textContent).join('\n')),images:[...document.querySelectorAll('.assistant-inline-photo img')].map(i=>({url:i.src,loaded:i.complete&&i.naturalWidth>0,float:getComputedStyle(i.closest('figure')).float,width:i.getBoundingClientRect().width})),overflow:document.documentElement.scrollWidth>innerWidth}));
const before=await snap();await page.screenshot({path:resolve(out,'production-chat-desktop.png'),fullPage:true});await page.reload();await page.locator('.assistant-answer-content').waitFor();await page.waitForFunction(()=>[...document.querySelectorAll('.assistant-inline-photo img')].some(i=>i.complete&&i.naturalWidth>0),null,{timeout:30000}).catch(()=>{});
const after=await snap();await page.setViewportSize({width:390,height:844});if(await page.locator('.assistant-inline-photo img').count())await page.locator('.assistant-inline-photo img').scrollIntoViewIfNeeded();const mobile=await snap();await page.screenshot({path:resolve(out,'production-chat-mobile.png'),fullPage:true});await writeFile(resolve(out,'production-read-report.json'),JSON.stringify({before,after,mobile,network,bodyStable:JSON.stringify(before.body)===JSON.stringify(after.body)},null,2));await browser.close();
