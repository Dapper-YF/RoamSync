import { publicPath } from "../auth/runtime";
import './ChengduDemoGallery.css';
export const CHENGDU_DEMO_ID = 'cdd02026-1029-4000-8000-000000000001';
export function ChengduDemoGallery({tripId, compact=false}:{tripId:string;compact?:boolean}) {
 if(tripId!==CHENGDU_DEMO_ID)return null;
 if(compact)return <img className="chengdu-demo-cover" src={publicPath("/demo/chengdu/skyline.jpg")} alt="成都高楼天际线与远处雪山"/>;
 return <section className="chengdu-demo-gallery" aria-label="成都旅行印象">
  <div className="chengdu-demo-intro"><span>CHENGDU · 3 DAYS</span><h2>看高楼，逛老街，吃一顿热气腾腾的火锅</h2><p>白天走进城市街巷，傍晚看楼宇亮灯；用三天时间，在都市繁华与成都烟火之间慢下来。</p><small>演示行程 · 两人参考预算 ¥3,000 · 2026.10.31—11.02 · 未预订</small></div>
  <div className="chengdu-demo-images"><figure><img src={publicPath("/demo/chengdu/skyline.jpg")} alt="从龙泉山拍摄的成都城市高楼与雪山"/><figcaption><strong>高楼与远山，成都的城市轮廓</strong><p>城市氛围参考照片；拍摄于龙泉山，不代表行程中每个街区都能看到这一视角。</p><small><a href="https://commons.wikimedia.org/wiki/File:雪山下的成都市天际线_Chengdu_skyline_with_snow_capped_mountains.jpg" target="_blank" rel="noreferrer">FISU · Wikimedia Commons</a> · <a href="https://creativecommons.org/licenses/by/3.0/" target="_blank" rel="noreferrer">CC BY 3.0</a> · 原图未修改，显示裁切</small></figcaption></figure>
  <figure><img src={publicPath("/demo/chengdu/hotpot.jpg")} alt="成都风味火锅与配菜"/><figcaption><strong>热气腾腾的一餐，把烟火气留给夜晚</strong><p>成都火锅风味示意，非本行程所选餐厅的菜品实拍；具体店铺与口味到店选择。</p><small><a href="https://commons.wikimedia.org/wiki/File:Chengdu_Hotpot.jpg" target="_blank" rel="noreferrer">Prince Roy · Wikimedia Commons</a> · <a href="https://creativecommons.org/licenses/by/2.0/" target="_blank" rel="noreferrer">CC BY 2.0</a> · 原图未修改，显示裁切</small></figcaption></figure></div>
 </section>;
}
