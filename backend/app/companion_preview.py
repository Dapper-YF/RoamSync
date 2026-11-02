"""Revocable, locally screened prose. Never a final approval or history writer."""
import re
from app.companion_answer_reliability import control_model_text
from app.answer_presentation import display_text


def eligible(context, need):
    tools = context.read_tool_context
    selected = tools.get('capability_selection', {})
    return bool(need.general_knowledge_allowed and not any((need.knowledge_required,
        need.source_required, need.live_fact_required, need.decision_history_required,
        need.trip_context_required, context.knowledge_context, context.place_context,
        tools.get('candidate_read'), tools.get('completed_execution'), tools.get('candidate_consultation')))
        and selected.get('intent') == 'direct' and not selected.get('capabilities')
        and not selected.get('read_tasks')
        and (not tools.get('task_context', {}).get('single_read_task') or
            tools['task_context'].get('original_request','').strip().rstrip('。！？!?') == context.current_message.strip().rstrip('。！？!?'))
        and not context.travel_goal.mutation_requested
        and not any(selected.get(k) for k in ('calculation','candidate_command','planning_draft','creation','saved_intentions'))
        and not re.search(r'预算|费用|多少钱|路线|距离|多久|走路|体力|省力|老人|轮椅|预约|余票|营业|天气|来源|引用|资料|保存|修改|安排|行程|自杀|自残|伤害|色情|暴力', context.current_message))


class PreviewSentences:
    def __init__(self, request, emit):
        self.request, self.emit = request, emit
        self.pending = ''
        self.stopped = False

    def feed(self, delta):
        if self.stopped: return
        self.pending += delta
        # Sentence punctuation, never commas. Keep headings/lists/code and
        # unclosed formatting in the tail; no timer simulates generation.
        while (match := re.search(r'[。！？!?](?:[”’」』])?', self.pending)):
            end = match.end()
            piece, self.pending = self.pending[:end], self.pending[end:]
            if '资料限制：' in piece:
                self.stopped = True
                return
            if re.search(r'[`~|\[\]<>]|^\s*(?:#{1,6}|[-*+] |\d+[.)、])',piece) or piece.count('**') % 2:
                continue
            from app.companion_grounding import _ATTRIBUTION
            if _ATTRIBUTION.search(piece) or re.search(r'https?://|knowledge_',piece): continue
            text = control_model_text(piece,self.request).text
            # Apply media delivery cleanup conservatively even before optional
            # model media hints arrive. Final full cleaning remains unchanged.
            text = display_text(text,media_reply=True)
            if text:
                self.emit('preview', delta=('\n\n' if piece.startswith('\n\n') else '')+text)
