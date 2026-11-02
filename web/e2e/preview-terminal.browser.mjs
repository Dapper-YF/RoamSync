// Deterministic transport faults in a real browser; no real model invocation.
import {chromium} from '@playwright/test';
import {writeFile} from 'node:fs/promises';
const out='../artifacts/preview-stream-20261102';
const browser=await chromium.launch({channel:'msedge',headless:true});const results=[];
try{
 for(const mode of ['rejected','interrupted','disconnect','replacement']){
  const ctx=await browser.newContext(),page=await ctx.newPage();
  const initial=await(await ctx.request.post('http://127.0.0.1:17411/api/v1/assistant/sessions',{data:{new_session:true}})).json();
  const topic=crypto.randomUUID();
  await ctx.addInitScript(({initial,topic,mode})=>{
   localStorage.setItem('roamsync.assistant.session.global',initial.id);localStorage.setItem('roamsync.discovery.topic',topic);
   const fetchOriginal=window.fetch.bind(window);
   window.fetch=async(...args)=>{
    if(!String(args[0]).endsWith('/messages/stream'))return fetchOriginal(...args);
    const request=JSON.parse(args[1].body),mid=request.message_id;
    window.testMid=mid;
    return new Response(new ReadableStream({start(controller){
     const send=e=>controller.enqueue(new TextEncoder().encode(`data: ${JSON.stringify({...e,session_id:initial.id,message_id:mid})}\n\n`));
     send({type:'preview',delta:'园林的花窗和水面值得慢慢欣赏。'});
     window.finishPreview=()=>{
      if(mode==='disconnect'){controller.close();return;}
      if(mode!=='replacement')send({type:'preview_end',state:mode});
      if(mode!=='replacement')send({type:'preview',delta:'迟到内容不应出现。'});
      const session={...initial,messages:[{id:mid,user:request.message,assistant:'最终反馈',dialogue_status:'complete',context:request.context}]};
      send({type:'session_update',phase:'answer',session});send({type:'done',session});controller.close();
     };
    }}),{headers:{'Content-Type':'text/event-stream'}});
   };
  },{initial,topic,mode});
  await page.goto('http://127.0.0.1:17411/assistant');
  await page.getByRole('textbox',{name:'告诉助手你的旅行想法'}).fill('苏州慢游');
  await page.getByRole('button',{name:'发送消息',exact:true}).click();
  await page.getByText('园林的花窗和水面值得慢慢欣赏。',{exact:true}).waitFor();
  await page.evaluate(()=>window.finishPreview());
  await page.getByText('园林的花窗和水面值得慢慢欣赏。',{exact:true}).waitFor({state:'hidden'});
  const late=await page.getByText('迟到内容不应出现。',{exact:true}).count();
  await page.reload();
  await page.getByRole('textbox',{name:'告诉助手你的旅行想法'}).waitFor();
  const restored=await ctx.request.get('http://127.0.0.1:17411/api/v1/assistant/sessions/'+initial.id);
  results.push({mode,late,storedMessages:(await restored.json()).messages.length});
  await ctx.close();
 }
}finally{await browser.close();await writeFile(out+'/browser-terminal.json',JSON.stringify(results,null,2));}
if(results.length!==4||results.some(r=>r.late||r.storedMessages))throw new Error('Terminal preview isolation failed');
console.log(JSON.stringify(results));
