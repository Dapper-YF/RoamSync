import {chromium} from '@playwright/test';
import {readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
const out=resolve('../artifacts/closeout-20261103'),base='http://127.0.0.1:17411';
const seed=JSON.parse(await readFile(resolve(out,'seed.json'),'utf8'));
const browser=await chromium.launch({channel:'msedge',headless:true});
const result={};
try {
 const ctx=await browser.newContext({viewport:{width:390,height:844}});
 await ctx.addInitScript(({sid,topic})=>{localStorage.setItem('roamsync.assistant.session.global',sid);localStorage.setItem('roamsync.discovery.topic',topic);},{sid:seed.session_id,topic:seed.topic_id});
 const page=await ctx.newPage();await page.goto(base+'/assistant');
 await page.locator('textarea').waitFor();
 const toggle=page.getByRole('button',{name:'查看候选',exact:true});
 await toggle.waitFor({timeout:15000});await toggle.click();
 result.mobileOpen=await page.evaluate(()=>({scale:visualViewport.scale,composerBottom:document.querySelector('.travel-assistant-composer').getBoundingClientRect().bottom,panelHeight:document.querySelector('.travel-assistant-candidate-panel').getBoundingClientRect().height,overflow:document.body.scrollWidth>innerWidth}));
 await page.screenshot({path:resolve(out,'mobile-candidate-open.png')});
 await page.getByRole('button',{name:'收起候选',exact:true}).click();
 await page.screenshot({path:resolve(out,'mobile-chat-final.png')});
 const map=JSON.parse(await readFile(resolve(out,'map-0-private.json'),'utf8'));
 const mapContext=await browser.newContext({viewport:{width:1366,height:768}});
 await mapContext.addInitScript(({sid,topic})=>{localStorage.setItem('roamsync.assistant.session.global',sid);localStorage.setItem('roamsync.discovery.topic',topic);},{sid:map.id,topic:map.conversation.topic_id});
 const mapPage=await mapContext.newPage();await mapPage.goto(base+'/assistant');
 await mapPage.locator('.assistant-place-map').waitFor({timeout:15000});
 await mapPage.locator('.amap-maps').waitFor({timeout:20000}).catch(()=>{});
 result.map={canvas:await mapPage.locator('.amap-maps').count(),labels:await mapPage.locator('.assistant-place-map-links').innerText()};
 await mapPage.screenshot({path:resolve(out,'map-final.png')});
 if(result.mobileOpen.scale!==1||result.mobileOpen.overflow||result.mobileOpen.composerBottom>844||!result.mobileOpen.panelHeight)throw Error('Mobile layout gate failed');
 console.log(JSON.stringify(result));
}finally{await writeFile(resolve(out,'browser-review.json'),JSON.stringify(result,null,2));await browser.close();}
