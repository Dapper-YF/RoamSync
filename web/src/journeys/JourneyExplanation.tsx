/** Keep the daily decision visible; retain complete AI rationale on demand. */
export function JourneyExplanation({texts}:{texts:Array<string|null|undefined>}) {
 const values=[...new Set(texts.filter((value):value is string=>!!value?.trim()).map(value=>value.trim()))];
 if(!values.length)return null;
 const text=values.join('\n\n');
 if(text.length<=150)return <p className="handbook-muted">{text}</p>;
 const sentence=/^.*?[。！？](?:[”」』])?/.exec(text)?.[0];
 const lead=sentence&&sentence.length<=150?sentence:'';
 return <div className="handbook-muted">
  {lead&&<p>{lead}</p>}
  <details><summary>查看完整选择理由与参考信息</summary>
   <p>以下是 AI 的选择说明；其中营业、费用、预约与现场条件仍需按来源核对。</p>
   {values.map((value,index)=><p key={index}>{value}</p>)}
  </details>
 </div>;
}
