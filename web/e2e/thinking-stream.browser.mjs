// Actual browser submissions, real model and isolated SQL. No production API.
import {chromium} from '@playwright/test';
import {readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
const out=resolve('..',process.env.ROAMSYNC_ACCEPTANCE_OUT||'artifacts/thinking-stream-20261102'),base=process.env.ROAMSYNC_ACCEPTANCE_URL||'http://127.0.0.1:17411';
const seed=JSON.parse(await readFile(resolve(out,'seed.json'),'utf8'));
const settings=await readFile(resolve('../.env'),'utf8');
const proxy=settings.split(/\r?\n/).find(l=>l.startsWith('CONTAINER_HTTPS_PROXY='))?.split('=').slice(1).join('=').trim().replace(/^['"]|['"]$/g,'').replace('host.docker.internal','127.0.0.1');
const browser=await chromium.launch({channel:'msedge',headless:true,...(proxy?{proxy:{server:proxy,bypass:'127.0.0.1,localhost'}}:{})});
const only=process.argv[2];
const results=only?await readFile(resolve(out,'browser.json'),'utf8').then(JSON.parse).catch(()=>[]):[];
async function scenario(name,question,candidate=false,cancelAfterPublish=false){
 const ctx=await browser.newContext({viewport:{width:1440,height:1000}}),page=await ctx.newPage();
 const record={name,question,events:[],errors:[]};results.push(record);
 page.on('pageerror',e=>record.errors.push(e.message));
 const followup=name==='regression-generate-confirm' ? JSON.parse(await readFile(resolve(out,'regression-generate-private.json'),'utf8')):null;
 const initial=followup || (candidate ? await(await ctx.request.get(base+'/api/v1/assistant/sessions/'+seed.session_id)).json()
   : await(await ctx.request.post(base+'/api/v1/assistant/sessions',{data:{new_session:true}})).json());
 record.beforeCandidate=initial.candidate ? {version:initial.candidate.draft_version,id:initial.candidate.prepared_id}:null;
 const topic=followup?.messages.at(-1).context.topic_id || (candidate?seed.topic_id:crypto.randomUUID());
 await ctx.addInitScript(({sid,topic})=>{localStorage.setItem('roamsync.assistant.session.global',sid);localStorage.setItem('roamsync.discovery.topic',topic);},{sid:initial.id,topic});
 await ctx.addInitScript(()=>{
   const original=window.fetch.bind(window);window.evidence={events:[],began:0,nodes:0};
   window.fetch=async(...args)=>{
     if(!String(args[0]).endsWith('/messages/stream'))return original(...args);
     const state=window.evidence;state.began=performance.now();state.beganEpoch=Date.now();state.mid=JSON.parse(args[1].body).message_id;
     const res=await original(...args);const reader=res.clone().body.getReader();
     void(async()=>{let text='',decoder=new TextDecoder();for(;;){const {done,value}=await reader.read();if(done)break;text+=decoder.decode(value,{stream:true});let cut;while((cut=text.indexOf('\n\n'))>=0){const frame=text.slice(0,cut);text=text.slice(cut+2);if(!frame.startsWith('data: '))continue;const e=JSON.parse(frame.slice(6));state.events.push({type:e.type,phase:e.phase,stage:e.stage,state:e.state,ms:performance.now()-state.began});if(e.type==='done'){state.done=e.session;state.doneMs=performance.now()-state.began;}if(e.type==='session_update'&&e.phase==='candidate')state.candidate=e.session.candidate;}}})().catch(e=>state.readerError=String(e));
     return res;
   };
   new MutationObserver(()=>{
     const s=window.evidence;if(!s.began)return;
     if(document.body.textContent.includes('正在生成，内容尚未确认'))s.previewLabelSeen=true;
     const turn=document.querySelector(`[data-message-id="${s.mid}"]`);
     if(turn&&s.node!==turn){s.node=turn;s.nodes++;}
     const body=turn?.querySelector('.assistant-answer-content');
     if(!s.firstReadable&&body?.textContent.trim()){s.firstReadable=performance.now()-s.began;s.firstText=body.textContent.slice(0,60);}
     if(!s.firstParagraph&&body?.textContent.trim().length>=20){s.firstParagraph=performance.now()-s.began;s.firstParagraphText=body.textContent.slice(0,120);}
     if(s.candidate&&!s.candidateVisible){
       const text=document.querySelector('[aria-label="当前旅行候选"]')?.innerText||'';
       if(text.includes(`候选版本 v${s.candidate.draft_version}`)){s.candidateVisible=performance.now()-s.began;s.candidateVisibleText=text;}
     }
   }).observe(document,{childList:true,subtree:true,characterData:true});
 });
 try{
   await page.goto(base+'/assistant');
   const input=page.getByRole('textbox',{name:'告诉助手你的旅行想法'});
   await input.waitFor();await page.waitForFunction(()=>!document.querySelector('textarea[placeholder]')?.disabled);
   await input.fill(question);await page.getByRole('button',{name:'发送消息',exact:true}).click();
   if(cancelAfterPublish){
     await page.waitForFunction(()=>!!window.evidence.candidateVisible,{},{timeout:140000});
     record.cancelRequested=await page.evaluate(()=>performance.now()-window.evidence.began);
     await page.getByRole('button',{name:'停止生成',exact:true}).click();
   }else {
     if(name==='preview-qualified') {
       await page.waitForFunction(()=>!!window.evidence.firstParagraph||!!window.evidence.done,{},{timeout:140000});
       await page.screenshot({path:resolve(out,name+'-reading.png')});
     }
     await page.waitForFunction(()=>!!window.evidence.done,{},{timeout:140000});
   }
   await page.waitForFunction(()=>!document.querySelector('[aria-label="停止生成"]'),{},{timeout:10000});
   const result=await page.evaluate(()=>{const {node,...safe}=window.evidence;return safe;});
   record.finalPreviewLabel=await page.getByText('正在生成，内容尚未确认',{exact:true}).count();
   const final=result.done||await(await ctx.request.get(base+'/api/v1/assistant/sessions/'+initial.id)).json();delete result.done;Object.assign(record,result);record.sessionId=final.id;
   const last=final.messages.at(-1);record.answerStatus=last.execution_summary?.answer_status;record.dialogueStatus=last.dialogue_status;
   record.modelEvents=last.execution_summary?.events?.filter(e=>['model','model_body_first','candidate_publish'].includes(e.stage));
   record.afterCandidate=final.candidate?{version:final.candidate.draft_version,id:final.candidate.prepared_id}:null;
   record.textMatchesBlocks=!last.presentation||last.assistant===last.presentation.text_blocks.map(b=>b.markdown).join('\n\n');
   record.imageCount=last.presentation?.inserts.filter(i=>i.type==='image').length??0;
   await writeFile(resolve(out,name+'-private.json'),JSON.stringify(final,null,2));
   await page.screenshot({path:resolve(out,name+'.png'),fullPage:true});
   const before=await page.locator(`[data-message-id="${last.id}"] .assistant-answer-content`).innerText();
   await page.reload();const answer=page.locator(`[data-message-id="${last.id}"] .assistant-answer-content`);await answer.waitFor();
   record.refreshMatches=before===await answer.innerText();
   const stored=await(await ctx.request.get(base+'/api/v1/assistant/sessions/'+final.id)).json();
   record.storedMatches=JSON.stringify(stored.messages.at(-1))===JSON.stringify(last);
   if(candidate&&final.candidate){record.day1Unchanged=['stops','windows','routes'].every(k=>JSON.stringify(initial.candidate[k].filter(x=>x.day_date===initial.candidate.start_date))===JSON.stringify(final.candidate[k].filter(x=>x.day_date===initial.candidate.start_date)));}
 }catch(e){record.errors.push(e.stack);await page.screenshot({path:resolve(out,name+'-failure.png')}).catch(()=>{});}
 finally{await ctx.close();await writeFile(resolve(out,'browser.json'),JSON.stringify(results,null,2));}
 console.log(JSON.stringify({name,errors:record.errors,readable:record.firstReadable,done:record.doneMs,answerStatus:record.answerStatus,versions:[record.beforeCandidate?.version,record.afterCandidate?.version]}));
}
try{
 if(only==='culture-long') await scenario('culture-long','请详细介绍苏州古典园林的文化特点和造园艺术，分几个小节讲讲，暂时不规划行程。');
 else if(only==='preview') await scenario('preview','苏州适合慢慢逛吗？有哪些有特色的体验？');
 else if(only==='preview-direct') await scenario('preview-direct','苏州适合慢慢逛吗？');
 else if(only==='preview-final') await scenario('preview-final','苏州适合慢慢逛吗？');
 else if(only==='preview-qualified') await scenario('preview-qualified','苏州适合慢慢逛吗？');
 else if(only==='baseline') await scenario('baseline','苏州适合慢慢逛吗？');
 else if(only==='regression-generate-confirm') await scenario('regression-generate-confirm','确认，2026年11月14日当天上午9:00到下午17:00。请现在生成这份候选行程，只预览，不正式保存。');
 else if(only==='regression-read') await scenario('regression-read','这份候选第一天的文化体验有什么特点？只讨论，不修改。',true);
 else if(only==='regression-edit') await scenario('regression-edit','请把第二天的艺圃换成留园，第一天的安排不要动。先给我看看修改后的版本，别保存。',true);
 else if(only==='regression-generate') await scenario('regression-generate','请生成2026年11月14日苏州一天的候选行程，上午9点到下午5点，安排拙政园和平江路两处，地点间步行，午餐和休息各留一小时。先看候选，不要正式保存。');
 else if(only==='candidate-cancel') await scenario('candidate-cancel','请把第二天的艺圃换回留园，第一天的安排不要动。先给我看看修改后的版本，别保存。',true,true);
 else if(only==='candidate-cancel-fixed') await scenario('candidate-cancel-fixed','请把第二天的留园换成艺圃，第一天的安排不要动。先给我看看修改后的版本，别保存。',true,true);
 else if(!only) {
 await scenario('simple','苏州适合慢慢逛吗？');
 await scenario('culture','详细介绍一下泉州开元寺的东西塔。');
 await scenario('candidate-read','这份候选里的拙政园有哪些园林景观值得慢慢看？如果有对应参考照片可以配一张。',true);
 await scenario('candidate-edit','请把第二天的留园换成艺圃，第一天的安排不要动。先给我看看修改后的版本，别保存。',true);
 }else throw new Error('Unknown acceptance scenario');
}finally{await browser.close();}
if(results.some(r=>r.errors.length))process.exitCode=1;
