import {render,screen,fireEvent} from '@testing-library/react';
import {describe,it,expect,vi} from 'vitest';
import {AssistantAnswer,type AnswerPresentation} from './AssistantAnswer';
vi.mock('../product/ExploreMap',()=>({ExploreMap:()=> <div aria-label="真实地点点位图"/>}));
const image={url:'https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ab/Garden.jpg/960px-Garden.jpg',source_url:'https://commons.wikimedia.org/wiki/File:Garden.jpg',description:'园林参考照片',topic:'拙政园',usage_basis:'commons_metadata_checked',license_url:'https://creativecommons.org/licenses/by-sa/4.0/',license_name:'CC BY-SA 4.0',attribution:'Photo Author',changes:'Commons缩略图',file_id:'42',sha1:'a'.repeat(40)};
const p:AnswerPresentation={version:1,text_sha256:'hash',text_blocks:[{id:'b0',markdown:'先说园林。'},{id:'b1',markdown:'接着聊街区。'}],resources:{i:image},inserts:[{after:'b0',type:'image',ref:'i'}]};
describe('persisted presentation',()=>{
 it('uses saved order even when topic is absent from the paragraph and survives remount',()=>{
  const first=render(<AssistantAnswer text="legacy text" presentation={p}/>);
  fireEvent.load(screen.getByRole('img',{hidden:true}));
  expect(screen.getByRole('img')).toHaveAttribute('referrerpolicy','no-referrer');
  expect(first.container.querySelector('.assistant-answer-block')?.querySelector('img')).not.toBeNull();
  expect(screen.queryByText('legacy text')).toBeNull();
  const html=first.container.textContent;first.unmount();
  const second=render(<AssistantAnswer text="changed legacy" presentation={JSON.parse(JSON.stringify(p))}/>);
  expect(second.container.textContent).toBe(html);
 });
 it('keeps source and license information, treats author as text and hides failed images',()=>{
  const {container}=render(<AssistantAnswer text="" presentation={{...p,resources:{i:{...image,attribution:'<img src=x onerror=alert(1)>'}}}}/>);
  const img=screen.getByRole('img',{hidden:true});fireEvent.load(img);
  fireEvent.click(screen.getByLabelText('图片来源与许可'));
  expect(screen.getByText(/来源元数据校验/)).toBeVisible();
  expect(screen.getByRole('link',{name:'CC BY-SA 4.0'})).toHaveAttribute('href',image.license_url);
  expect(container.querySelectorAll('img')).toHaveLength(1);
  fireEvent.error(img);expect(container.querySelector('figure')).toBeNull();
  expect(screen.getByText('先说园林。')).toBeVisible();
 });
 it('rejects arbitrary remote and lookalike Wikimedia hosts',()=>{
  for(const url of ['https://example.org/a.jpg','https://thumb.wikimedia.org.evil.org/a.jpg','https://user:secret@thumb.wikimedia.org/wikipedia/commons/a.jpg']){
   const r=render(<AssistantAnswer text="" presentation={{...p,resources:{i:{...image,url}}}}/>);
   expect(r.container.querySelector('img')).toBeNull();r.unmount();
  }
 });
 it('renders complete tables and quotes without losing block boundaries',()=>{
  render(<AssistantAnswer text="" presentation={{...p,inserts:[],text_blocks:[{id:'b0',markdown:'| 地点 | 体验 |\n| --- | --- |\n| 园林 | 慢游 |'},{id:'b1',markdown:'> 留些时间\n> 感受生活'}]}}/>);
  expect(screen.getByRole('table')).toBeVisible();expect(document.querySelector('blockquote')).not.toBeNull();
 });
});
