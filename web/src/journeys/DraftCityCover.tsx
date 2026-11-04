import {useEffect,useState} from "react";
import {loadCityPhotos} from "./HandbookPhotos";
import {approvedPhotos} from "../data/placeContentRepository";
import {PlaceCover} from "../components/PlacePhotos";
import type {ExplorePhoto} from "../domain/explore";

// These are deliberately labeled illustrations, never evidence of a visited POI.
const landscapes:Record<string,[string,string,string]> = {
  淮安:["运河","canal","#9bbdb0"],成都:["街巷","roof","#caaf91"],厦门:["海湾","sea","#9dbfc4"],
  武汉:["江桥","bridge","#a1b8aa"],青岛:["海岸","sea","#9eafc2"],无锡:["水巷","canal","#b0be9d"],
  苏州:["水巷","canal","#acc6ae"],杭州:["湖岸","canal","#adc3ab"],南京:["城郭","roof","#bcc5a8"],
};
function Postcard({city}:{city:string}){
  const [label,scene,color]=landscapes[city]||["旅行","hills","#bcc8b2"];
  return <div className="city-postcard" style={{backgroundColor:color}}><svg viewBox="0 0 400 120" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
    <circle cx="313" cy="32" r="17" fill="#faf0cf"/><path d="M0 78 Q60 32 119 65 T233 58 T400 55 V120 H0Z" fill="#e8ecd7"/>
    <path d="M0 86 Q75 52 148 77 T290 68 T400 68 V120 H0Z" fill="#88aa96"/>
    {scene==="sea"?<><path d="M0 83 Q100 66 170 81 T400 82 V120 H0Z" fill="#6c9da5"/><path d="M220 84h37l-6 5h-27z M239 54v28h-17z M241 61l12 20h-12z" fill="#fff1d7"/></>:
    scene==="bridge"||scene==="canal"?<><path d="M0 88 Q110 72 238 88 T400 84 V120 H0Z" fill="#76a29a"/>
      <path fill="#536f63" fillRule="evenodd" d={scene==="bridge"?"M32 71h325v6H32z M78 54h4v34h-4z M285 54h4v34h-4z M78 56q104 33 209 0v3Q183 92 78 59z":"M66 87q62-60 132 0h-28q-37-36-78 0z"}/>
      <path d="M23 92q54-7 105 0m98 9q45-5 79-1" fill="none" stroke="#e2ead9" strokeWidth="2"/></>:
    scene==="roof"?<g fill="#687f6e"><path d="M25 75l35-22 35 22 -9 1v17H35V76z M104 78l43-25 44 25 -9 1v17h-69V79z M215 80l29-17 32 17 -7 1v11h-49V81z"/></g>:null}
    </svg><span>{city} · {label}插画</span></div>;
}
export function DraftCityCover({city}:{city:string}){
  const key=city.trim().replace(/市$/,"");
  const [photo,setPhoto]=useState<{key:string;photo:ExplorePhoto}>();
  useEffect(()=>{let live=true;loadCityPhotos(key).then(items=>{const image=items.flatMap(p=>approvedPhotos(p.images,p.ref.place_id,p.ref.external_ref.provider_place_id))[0];if(live&&image)setPhoto({key,photo:image});}).catch(()=>{});return()=>{live=false;};},[key]);
  return <div className="draft-city-cover">{photo?.key===key?<PlaceCover photos={[photo.photo]}/>:<Postcard city={key}/>}</div>;
}
