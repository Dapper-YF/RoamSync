// One ordinary Chat on local3000. No itinerary generation/adoption/save action.
import {chromium} from '@playwright/test';
import {mkdir,writeFile,readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
const out=resolve('../artifacts/rich-content-release-20261031');await mkdir(out,{recursive:true});
const browser=await chromium.launch({channel:'msedge',headless:true});
const context=await browser.newContext({viewport:{width:1440,height:1000}});const page=await context.newPage();
const report={base:'http://127.0.0.1:3000',errors:[]};
page.on('pageerror',e=>report.errors.push(e.message));
try{
 await page.goto('http://127.0.0.1:3000/assistant');
 await page.waitForFunction(()=>!document.querySelector('button[aria-label="发送消息"]')?.disabled || !document.querySelector('textarea')?.disabled);
 const newSession=page.waitForResponse(r=>r.url().endsWith('/assistant/sessions')&&r.request().method()==='POST'&&r.request().postData()?.includes('new_session'));
 await page.getByRole('button',{name:'新对话',exact:true}).click();
 const initialized=await (await newSession).json();
 await page.waitForFunction(()=>!document.querySelector('button[aria-label="新对话"]')?.disabled);
 const question='请介绍苏州拙政园远香堂的建筑外观，配一张远香堂的参考照片。';
 await page.getByRole('textbox',{name:'告诉助手你的旅行想法'}).fill(question);
 await page.waitForFunction(()=>!document.querySelector('button[aria-label="发送消息"]')?.disabled);
 await page.getByRole('button',{name:'发送消息',exact:true}).click();
 await page.locator('.assistant-answer-content').last().waitFor({timeout:90000});
 await page.getByRole('button',{name:'发送消息',exact:true}).waitFor();
 await page.waitForFunction(()=>!document.querySelector('button[aria-label="发送消息"]')?.disabled || !!document.querySelector('.assistant-answer-content'));
 let session;
 for(let i=0;i<30;i++){session=await (await context.request.get('http://127.0.0.1:3000/api/v1/assistant/sessions/'+initialized.id)).json();if(session.messages?.at(-1)?.presentation)break;await page.waitForTimeout(1000);}
 if(!session?.messages?.length)throw Error('No persisted response');
 await writeFile(resolve(out,'production-chat.json'),JSON.stringify(session,null,2));
 report.sessionId=session.id;report.presentation=session.messages.at(-1).presentation;
 if(!session.messages.at(-1).presentation?.inserts?.some(i=>i.type==='image'))throw Error('No admitted image; see persisted media_attempts');
 await page.waitForFunction(()=>[...document.querySelectorAll('.assistant-inline-photo img')].some(i=>i.complete&&i.naturalWidth>0),null,{timeout:25000});
 const before=await page.locator('.assistant-answer-content').last().textContent();
 const image=page.locator('.assistant-inline-photo img').last();
 report.images=await image.evaluate(i=>({url:i.src,loaded:i.complete&&i.naturalWidth>0,width:i.getBoundingClientRect().width,float:getComputedStyle(i.closest('figure')).float}));
 await page.screenshot({path:resolve(out,'production-chat-desktop.png'),fullPage:true});
 await page.reload();await page.locator('.assistant-answer-content').last().waitFor();
 report.reloadBodyMatches=before===await page.locator('.assistant-answer-content').last().textContent();
 await page.setViewportSize({width:390,height:844});await page.locator('.assistant-inline-photo img').last().scrollIntoViewIfNeeded();
 report.mobile=await page.evaluate(()=>({overflow:document.documentElement.scrollWidth>innerWidth,float:getComputedStyle(document.querySelector('.assistant-inline-photo')).float}));
 await page.screenshot({path:resolve(out,'production-chat-mobile.png'),fullPage:true});
 report.sessionId=session.id;report.presentation=session.messages.at(-1).presentation;
 if(!report.reloadBodyMatches||report.mobile.overflow||report.images.float!=='right')throw Error('Presentation layout/reload gate failed');
}catch(e){report.errors.push(e.stack);report.pageText=await page.locator('body').innerText().catch(()=> '');await page.screenshot({path:resolve(out,'production-browser-failure.png'),fullPage:true}).catch(()=>{});}finally{await writeFile(resolve(out,'production-browser-report.json'),JSON.stringify(report,null,2));await browser.close();}
console.log(JSON.stringify(report,null,2));if(report.errors.length)process.exitCode=1;
