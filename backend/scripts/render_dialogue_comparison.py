"""Render exact persisted replies; no paraphrasing or omitted failed turns."""
import html
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/dialogue-repair-20261117'

def main():
    before=json.loads((OUT/'before.json').read_text(encoding='utf-8'))
    after=json.loads((OUT/'after-delivery.json').read_text(encoding='utf-8'))
    assert len(before['records'])==len(after['records'])==12
    indexed={(r['scenario'],r['turn']):r for r in before['records']}
    newer={(r['scenario'],r['turn']):r for r in after['records']}
    sections=[]
    md=['# RoamSync 修改前后完整对话','',
        '同一组固定问题、同一配置模型；修改前后使用独立会话。以下正文逐字取自服务端持久化消息，没有润色或省略失败。地点和网页由实际服务查询，时点与检索结果可能变化。不是盲评或统计性提升率。',
        '', '范围：完整 send_message、独立 PostgreSQL、实际 GLM/高德/网页适配器及刷新读回。未操作浏览器。正式服务未发布。','']
    for domain in after['cases']:
        md += ['## '+domain,'']
        turns=[]
        for number in range(1,5):
            old,new=indexed[domain,number],newer[domain,number]
            assert old['user']==new['user']
            a=old.get('answer') or '[请求失败]'
            b=new.get('answer') or '[请求失败]'
            md += [f'### 第{number}轮', '', '**用户**：'+new['user'],'', '**修改前**','',a,'', '**修改后**','',b,'',
                f"耗时：修改前 {old['seconds']} 秒；修改后 {new['seconds']} 秒。修改后状态：{new.get('turn_record',{}).get('execution_summary',{}).get('answer_status','error')}。",'']
            def cell(label,text,record):
                status=record.get('turn_record',{}).get('execution_summary',{}).get('answer_status','error')
                return f'<article><header>{label}<small>{record["seconds"]}s · {html.escape(status)}</small></header><div class="answer">{html.escape(text)}</div></article>'
            turns.append(f'<section class="turn"><h3>第 {number} 轮</h3><div class="user">{html.escape(new["user"])}</div><div class="pair">'+cell('修改前',a,old)+cell('修改后',b,new)+'</div></section>')
        sections.append(f'<section id="{domain}"><h2>{domain}</h2>'+''.join(turns)+'</section>')
    holdout=OUT/'holdout/after-delivery.json'
    if holdout.exists():
        data=json.loads(holdout.read_text(encoding='utf-8'))
        md+=['## 补充场景：完整原文','', '这些场景未用于最初开发，补测中也暴露过失败；历次记录均保留。最终重跑不能称为仍未见过的盲测。','']
        extra=[]
        for r in sorted(data['records'],key=lambda r:(r['scenario'],r['turn'])):
            md += [f"### {r['scenario']} · 第{r['turn']}轮",'',r['user'],'',r.get('answer','[请求失败]'),'']
            extra.append('<details><summary>'+html.escape(r['scenario']+' · '+str(r['turn']))+'</summary><div class="user">'+html.escape(r['user'])+'</div><div class="answer">'+html.escape(r.get('answer') or '[请求失败]')+'</div></details>')
        sections.append('<section id="extra"><h2>补充场景</h2>'+''.join(extra)+'</section>')
    doc='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>RoamSync · 对话修复前后</title><style>
    *{box-sizing:border-box}body{margin:0;background:#f3f5f6;color:#21333a;font:16px/1.85 system-ui,"Microsoft YaHei",sans-serif}main{max-width:1280px;margin:0 auto;padding:40px 28px}h1{font-size:32px;line-height:1.35;margin-bottom:12px}h2{margin-top:55px;font-size:25px}h3{font-size:16px;color:#52656d}p{max-width:900px}nav{position:sticky;top:0;z-index:1;background:#f3f5f6ed;padding:14px 0;border-bottom:1px solid #ccd7da;backdrop-filter:blur(8px)}a{color:#156c69;margin-right:25px} .turn{margin:24px 0 42px}.user{padding:16px 20px;border-left:4px solid #157e76;background:#e6f0ed;border-radius:8px;margin-bottom:18px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:20px}article{border:1px solid #d9e1e4;background:white;border-radius:12px;overflow:hidden}header{font-weight:700;padding:12px 20px;background:#e9eef0;border-bottom:1px solid #d9e1e4}article:nth-child(2) header{background:#dfede7}small{float:right;font-size:12px;color:#536870;font-weight:400}.answer{padding:20px;white-space:pre-wrap;overflow-wrap:anywhere}.note{color:#607079;font-size:14px}details{background:white;border:1px solid #d9e1e4;margin:15px 0;border-radius:8px;padding:16px}summary{cursor:pointer}@media(max-width:800px){main{padding:24px 16px}.pair{grid-template-columns:1fr}h1{font-size:26px}}
    </style><main><div class="note">RoamSync · 真实服务对话记录 · 2026-11-17</div><h1>修复前后，逐轮对照</h1><p>每条回复直接读取服务端保存的原文。相同问题在两个独立会话中连续发送，未润色，也未省略最终测试中的失败。你可以直接判断它有没有回答问题、承接纠正，并帮助做选择。</p><p class="note">真实模型与地点服务；独立数据库；已核对刷新读回。检索结果可能随查询时点变化。这是对话服务测试，不是浏览器或盲评验收。状态 complete 只说明回答已完成，不代表事实全部正确。</p><p class="note" style="background:#fff1d6;border-left:4px solid #bd862b;padding:14px 18px">审读结论：餐饮首轮仍含未核实的口味适配和步行判断，后续才承认未知；整体内容质量尚未达到可发布标准。下方保留这些原文，不用服务完成数代替质量结论。</p><nav><a href="#日常交流">日常交流</a><a href="#景点推荐">景点推荐</a><a href="#美食推荐">美食推荐</a><a href="#extra">补充场景</a></nav>'''+''.join(sections)+'</main></html>'
    (OUT/'对话对照.html').write_text(doc,encoding='utf-8')
    (OUT/'对话对照.md').write_text('\n'.join(md),encoding='utf-8')

if __name__=='__main__':main()
