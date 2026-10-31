"""Bounded followups after recorded media-policy fixes; first attempts retained."""
import runpy,json
from pathlib import Path
d=runpy.run_path(str(Path(__file__).with_name('rich-content-live.py')))
ask,session=d['ask'],d['session']
ask('destination-recheck',session(),'请介绍苏州拙政园的园林景观。','苏州')
ask('map-recheck',session(),'请查询苏州拙政园和平江路的位置关系，只看地点分布，不需要具体交通路线。','苏州')
s=json.loads(Path('artifacts/rich-content-20261031/planner-first.json').read_text(encoding='utf-8'))
s=ask('planner-clarified',s,'预算是这一天每人总计500元，只含门票、市内公交和餐饮，不含住宿和往返苏州的大交通。继续刚才的一日游候选，11月14日9点到17点，拙政园和苏州博物馆，留午餐休息，先预览不要正式保存。','苏州')
if s.get('candidate'):
    ask('candidate-consult-first',s,'这份候选里拙政园有什么值得慢慢看的园林景观？','苏州')
