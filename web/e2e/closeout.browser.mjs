// Bounded real-service acceptance. Only the isolated server is writable.
import {chromium} from '@playwright/test';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {resolve} from 'node:path';
const out=resolve('../artifacts/closeout-20261103');
const base=process.env.ROAMSYNC_CLOSEOUT_URL||'http://127.0.0.1:17411';
if(!['http://127.0.0.1:17411','http://127.0.0.1:17415'].includes(base))throw Error('Only isolated closeout servers may be written');
await mkdir(out,{recursive:true});
const browser=await chromium.launch({channel:'msedge',headless:true});
const ctx=await browser.newContext({viewport:{width:1366,height:768}});
const page=await ctx.newPage();
const errors=[];page.on('pageerror',e=>errors.push(e.message));
await ctx.addInitScript(()=>{
 const fetchOriginal=window.fetch.bind(window);
 window.fetch=async(...args)=>{
  const response=await fetchOriginal(...args);
  if(String(args[0]).endsWith('/messages/stream')) {
   window.closeoutDone=false;
   const reader=response.clone().body.getReader();
   void(async()=>{let text='';const decoder=new TextDecoder();for(;;){const {done,value}=await reader.read();if(done){window.closeoutDone=true;break;}text+=decoder.decode(value,{stream:true});let cut;while((cut=text.indexOf('\n\n'))>=0){const frame=text.slice(0,cut);text=text.slice(cut+2);if(frame.startsWith('data: ')){const event=JSON.parse(frame.slice(6));if(['done','error'].includes(event.type))window.closeoutDone=true;}}}})().catch(()=>{window.closeoutDone=true;});
  }
  return response;
 };
});
const mode=process.argv[2]||'map';
const cases={
 map:['苏州拙政园和平江路离得远吗，怎么走？'],
 alias:['泉州开元寺的东西塔有什么特别之处？'],
 explore:['嗨，今天有点累，想随便聊聊。','苏州值得去吗？先了解一下，不做行程。','苏州和泉州的文化体验有什么不同？'],
 generate:['我想2026年11月14日去苏州玩一天，看一个园林和一条老街，节奏轻松，上午9:00到下午17:00。请生成候选行程，只预览，不正式保存。'],
 'generate-confirm':['确认，2026年11月14日当天上午9:00到下午17:00。请现在生成这份候选行程，只预览，不正式保存。'],
 candidate:['泉州开元寺的东西塔有什么特别之处？只咨询，不改变苏州候选。','请把第二天的留园换成艺圃，第一天的安排不要动。先给我看看修改后的版本，别保存。'],
 quality:['苏州和泉州的文化体验有什么不同？','苏州2026年11月14日会下雨吗？如果预报还不可靠请说清楚。'],
 'candidate-finish':['还是把第二天的艺圃换回留园，第一天不动。只预览，不保存。','确认，请把当前这份候选正式保存到我的安排。'],
};
try {
 const seed=['layout','candidate','candidate-finish','save-button'].includes(mode)?JSON.parse(await readFile(resolve(out,'seed.json'),'utf8')):null;
 const followup=mode==='generate-confirm'?JSON.parse(await readFile(resolve(out,'generate-0-private.json'),'utf8')):null;
 const session=followup|| (seed?await(await ctx.request.get(base+'/api/v1/assistant/sessions/'+seed.session_id)).json():await(await ctx.request.post(base+'/api/v1/assistant/sessions',{data:{new_session:true}})).json());
 await ctx.addInitScript(({id,topic})=>{localStorage.setItem('roamsync.assistant.session.global',id);localStorage.setItem('roamsync.discovery.topic',topic);},{id:session.id,topic:seed?.topic_id||followup?.conversation.topic_id||crypto.randomUUID()});
 await page.goto(base+'/assistant');
 await page.locator('textarea').waitFor();
 const results=[];
 if(mode==='save-button') {
  const response=page.waitForResponse(r=>r.url().endsWith('/candidate-decision'),{timeout:90000});
  await page.getByRole('button',{name:'保存到我的安排',exact:true}).click();
  const savedResponse=await response;await savedResponse.finished();await page.waitForTimeout(500);
  const actual=await(await ctx.request.get(base+'/api/v1/assistant/sessions/'+session.id)).json();
  await writeFile(resolve(out,'save-button-private.json'),JSON.stringify(actual,null,2));
  results.push({http:savedResponse.status(),stage:actual.candidate?.stage,trip:actual.candidate?.trip_id,alerts:await page.locator('[role="alert"]').allTextContents()});
  await page.screenshot({path:resolve(out,'saved-candidate.png')});
  if(actual.candidate?.trip_id){await page.goto(base+'/trips/'+actual.candidate.trip_id);await page.waitForTimeout(1000);await page.screenshot({path:resolve(out,'saved-arrangement.png')});}
 } else if(mode==='layout') {
  for(const [width,height] of [[1366,768],[1920,1080],[1440,900],[390,844]]) {
   await page.setViewportSize({width,height});await page.waitForTimeout(300);
   const geometry=await page.evaluate(()=>{const box=s=>{const e=document.querySelector(s),r=e?.getBoundingClientRect();return r?{top:r.top,bottom:r.bottom,width:r.width,height:r.height,scrollHeight:e.scrollHeight}:null};return {dpr:devicePixelRatio,scale:visualViewport.scale,header:box('.rxp-header'),chat:box('.travel-assistant-messages'),composer:box('.travel-assistant-composer'),candidate:box('.travel-assistant-candidate-panel'),bodyWidth:document.body.scrollWidth};});
   results.push({width,height,...geometry});await page.screenshot({path:resolve(out,`layout-${process.env.LABEL||'before'}-${width}.png`)});
  }
 } else for(const question of cases[mode]||[]) {
  await page.locator('textarea').fill(question);
  const response=page.waitForResponse(r=>r.url().endsWith('/messages/stream'),{timeout:180000});
  await page.getByRole('button',{name:'发送消息',exact:true}).click();
  await response;await page.waitForFunction(()=>window.closeoutDone,{},{timeout:180000});await page.waitForTimeout(500);
  const actual=await(await ctx.request.get(base+'/api/v1/assistant/sessions/'+session.id)).json();
  await writeFile(resolve(out,`${mode}-${results.length}-private.json`),JSON.stringify(actual,null,2));
  const last=actual.messages?.at(-1),alerts=await page.locator('[role="alert"]').allTextContents();
  results.push({question,persistedUser:last?.user,text:last?.user===question?last?.assistant:null,status:last?.user===question?last?.dialogue_status:'request_rejected',candidate:actual.candidate?.draft_version||null,alerts});
  await page.screenshot({path:resolve(out,`${mode}-${results.length}.png`)});
 }
 await writeFile(resolve(out,`${mode}-${process.env.LABEL||'before'}.json`),JSON.stringify({results,errors},null,2));
 console.log(JSON.stringify({mode,results,errors},null,2));
}finally{await browser.close();}
