import {act,fireEvent,render,screen} from '@testing-library/react';
import {expect,it,vi} from 'vitest';
import {AssistantAnswer,type AnswerPresentation,type AnswerSearch} from './AssistantAnswer';

const image:AnswerSearch['images'][number]={url:'/api/v1/media/place-images/park-1-960.jpg',
  source_url:'https://commons.wikimedia.org/wiki/File:park.jpg',description:'园林照片',topic:'园林',
  usage_basis:'reviewed_commons_license',attribution:'Photo Author',license_name:'CC BY 3.0',
  license_url:'https://creativecommons.org/licenses/by/3.0/'};
function presentation(status:NonNullable<AnswerPresentation['image_delivery']>['status']='awaiting_browser',requested=true):AnswerPresentation {
  return {version:1,text_sha256:'body-fingerprint',text_blocks:[{id:'b0',markdown:'正文完整保留。'}],
    inserts:status==='awaiting_browser'?[{after:'b0',type:'image',ref:'image-0'}]:[],
    resources:status==='awaiting_browser'?{'image-0':image}:{},
    image_delivery:{requested,status,lookup_started:true,admitted_count:status==='awaiting_browser'?1:0}};
}

it('distinguishes admitted resources from actual loading and shows no success announcement',()=>{
  render(<AssistantAnswer text="正文完整保留。" messageKey="s:m" presentation={presentation()}/>);
  expect(screen.getByRole('status')).toHaveTextContent('照片加载中');
  const img=screen.getByRole('img',{hidden:true});expect(img).not.toBeVisible();
  fireEvent.load(img);expect(img).toBeVisible();expect(screen.queryByRole('status')).toBeNull();
  expect(screen.getByText('园林 · 参考照片')).toBeVisible();
  expect(screen.getByRole('link',{name:'CC BY 3.0'})).toHaveAttribute('href',image.license_url);
});

it('loads same-origin reviewed photos through the deployment base path',()=>{
  vi.stubEnv('BASE_URL','/roamsync/');
  try {
    render(<AssistantAnswer text="正文" presentation={presentation()}/>);
    expect(screen.getByRole('img',{hidden:true})).toHaveAttribute('src','/roamsync/api/v1/media/place-images/park-1-960.jpg');
  } finally { vi.unstubAllEnvs(); }
});

it("locates an inline photo only by its matched place ID and keeps access to credits", () => {
  const answer = presentation();
  answer.resources["image-0"] = { ...image, place_id: "museum" };
  const locate = vi.fn();
  const resolvePhotoLocation = vi.fn((id: string) => id === "museum" ? { label: "博物馆", locate } : undefined);
  render(<AssistantAnswer text="正文" presentation={answer} resolvePhotoLocation={resolvePhotoLocation} />);
  fireEvent.load(screen.getByRole("img", { hidden: true }));
  fireEvent.click(screen.getByRole("button", { name: "通过照片在地图上定位博物馆" }));
  expect(resolvePhotoLocation).toHaveBeenCalledWith("museum");
  expect(locate).toHaveBeenCalledTimes(1);
  expect(screen.getByRole("link", { name: "图片来源" })).toHaveAttribute("href", image.source_url);
});

it('reports browser failure beside the intact text and resets for a different message',()=>{
  const p=presentation();const {rerender,container}=render(<AssistantAnswer text="正文完整保留。" messageKey="s:m1" presentation={p}/>);
  const old=screen.getByRole('img',{hidden:true});fireEvent.error(old);
  expect(screen.getByRole('status')).toHaveTextContent('照片未能加载');expect(container.querySelector('figure')).toBeNull();
  expect(screen.getByText('正文完整保留。')).toBeVisible();
  rerender(<AssistantAnswer text="正文完整保留。" messageKey="s:m2" presentation={p}/>);
  const current=screen.getByRole('img',{hidden:true});expect(screen.getByRole('status')).toHaveTextContent('照片加载中');
  fireEvent.load(old);expect(screen.getByRole('status')).toHaveTextContent('照片加载中');
  fireEvent.load(current);expect(screen.queryByRole('status')).toBeNull();fireEvent.error(old);
  expect(current).toBeVisible();expect(screen.queryByRole('status')).toBeNull();
});

it('separates no reliable resource, server/network failure and unresolved identity',()=>{
  const {rerender}=render(<AssistantAnswer text="正文" presentation={presentation('no_resource')}/>);
  expect(screen.getByRole('status')).toHaveTextContent('来源和许可都能确认');
  rerender(<AssistantAnswer text="正文" presentation={presentation('unavailable')}/>);
  expect(screen.getByRole('status')).toHaveTextContent('暂时无法获取');
  rerender(<AssistantAnswer text="正文" presentation={presentation('subject_unclear')}/>);
  expect(screen.getByRole('status')).toHaveTextContent('名称和城市');
});

it('ordinary optional media failures do not add photo task notices',()=>{
  render(<AssistantAnswer text="正文" presentation={presentation('awaiting_browser',false)}/>);
  expect(screen.queryByRole('status')).toBeNull();fireEvent.error(screen.getByRole('img',{hidden:true}));
  expect(screen.queryByRole('status')).toBeNull();expect(screen.getByText('正文完整保留。')).toBeVisible();
});

it('keeps a slow browser request pending until actual load, without a false deadline failure',()=>{
  vi.useFakeTimers();
  try{
    render(<AssistantAnswer text="正文" messageKey="s:slow" presentation={presentation()}/>);
    const image=screen.getByRole('img',{hidden:true});act(()=>vi.advanceTimersByTime(30000));
    expect(screen.getByRole('status')).toHaveTextContent('照片加载中');fireEvent.load(image);
    expect(image).toBeVisible();expect(screen.queryByRole('status')).toBeNull();
  }finally{vi.useRealTimers();}
});
