import {act, cleanup, fireEvent, render, screen} from '@testing-library/react';
import {afterEach, expect, it, vi} from 'vitest';
import {HandbookPhoto} from './HandbookPhotos';
import JourneyCityCover from './JourneyCityCover';

const ref={place_id:'canonical-park',external_ref:{provider:'amap' as const,provider_place_id:'B001'}};
const image={url:'/api/v1/media/place-images/park-960.jpg',thumbnail_url:'/api/v1/media/place-images/park-480.jpg',
  source_url:'https://commons.wikimedia.org/wiki/File:park.jpg',attribution:'Author',title:'公园历史照片',
  provider:'wikimedia_commons',usage_basis:'reviewed_commons_license',place_ref:ref,
  license_name:'CC0',license_url:'https://creativecommons.org/publicdomain/zero/1.0/'};
const response=(data:unknown)=>({ok:true,json:async()=>data}) as Response;
afterEach(()=>{cleanup();vi.unstubAllGlobals();});

it('keeps unknown places text-only and never searches for unreviewed images',async()=>{
  const fetcher=vi.fn(async()=>response({items:[]}));vi.stubGlobal('fetch',fetcher);
  render(<div><h3>拙政园 · 10:00</h3><HandbookPhoto city="苏州无审核" name="拙政园" placeRef={ref}/></div>);
  await act(async()=>{});
  expect(screen.queryByRole('img')).toBeNull();
  expect(screen.getByText('拙政园 · 10:00')).toBeVisible();
  expect(fetcher.mock.calls).toHaveLength(1);
});

it('does not fetch a place photo without a bound place identity',async()=>{
  const fetcher=vi.fn();vi.stubGlobal('fetch',fetcher);
  render(<><HandbookPhoto city="成都"/><HandbookPhoto city="成都" name="午餐"/></>);
  await act(async()=>{});
  expect(fetcher).not.toHaveBeenCalled();expect(screen.queryByRole('img')).toBeNull();
});

it('falls back to a reviewed same-city photo after a local cover fails', async () => {
  const fetcher = vi.fn(async () => response({items:[
    {ref,name:'其他城市的公园',city:'杭州',images:[image]},
    {ref,name:'苏州的公园',city:'苏州',images:[image]},
  ]}));
  vi.stubGlobal('fetch',fetcher);
  render(<JourneyCityCover city="苏州市" hero />);
  expect(fetcher).not.toHaveBeenCalled();
  fireEvent.error(screen.getByRole('img',{name:'苏州 · 拙政园'}));
  const cover=await screen.findByRole('img',{name:'苏州 · 苏州的公园'});
  expect(cover).toHaveAttribute('src',image.url);
  expect(fetcher).toHaveBeenCalledTimes(1);
  fireEvent.error(cover);
  expect(screen.queryByRole('img')).toBeNull();
});

it('shows the exact reviewed asset and retains license information',async()=>{
  const place={ref,name:'人民公园',city:'成都审核测试',location:{longitude:104,latitude:30},images:[image]};
  vi.stubGlobal('fetch',vi.fn(async()=>response({items:[place]})));
  render(<HandbookPhoto city={place.city} name="茶艺体验" placeRef={ref} coordinates={[104,30]}/>);
  const img=await screen.findByRole('img');expect(img).toHaveAttribute('src',image.url);
  expect(screen.getByText('CC0')).toHaveAttribute('href',image.license_url);
  fireEvent.error(img);expect(screen.queryByRole('img')).toBeNull();
  expect(screen.getByRole('status')).toHaveTextContent('地点信息仍可使用');
});

it('does not display a stale catalog after switching the current activity',async()=>{
  let finish!:(value:Response)=>void;
  vi.stubGlobal('fetch',vi.fn(()=>new Promise<Response>(resolve=>{finish=resolve;})));
  const {rerender}=render(<HandbookPhoto city="切换测试" name="人民公园" placeRef={ref}/>);
  rerender(<HandbookPhoto city="切换测试" name="另一地点" placeRef={{...ref,place_id:'other'}}/>);
  await act(async()=>{finish(response({items:[{ref,name:'人民公园',city:'切换测试',location:{longitude:104,latitude:30},images:[image]}]}));});
  expect(screen.queryByRole('img')).toBeNull();
});
