"""Enforce literal edit outcomes without inventing new recommendations."""
import re

from .edit_scope import clauses, current_action
from app.planning_continuation import PreviewNeedsInput


def added_count(message):
    values = []
    for clause in clauses(message):
        for match in re.finditer(r'(?:再加|增加|添加|加上|加)([一二两三四五六七八九十]|\d{1,2})[个处](?:景点|地点|景区)', clause):
            if current_action(message, clause, match.start()):
                value = match[1]
                values.append(int(value) if value.isdigit() else {'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9,'十':10}[value])
    return values[0] if len(values) == 1 else None


def each_day_add(message):
    return any(re.search(r'每天|每日|每一天', clause) and added_count(clause) is not None
        for clause in clauses(message))


def same_stop(left, right):
    if left.kind != right.kind:
        return False
    if left.provider_place_id and right.provider_place_id:
        return left.provider_place_id == right.provider_place_id
    def name(item):
        return re.sub(r'(?:风景名胜区|风景区|景区)$', '', item.name)
    return name(left) == name(right)


def removes_or_moves(message):
    return any(current_action(message, clause, match.start())
        for clause in clauses(message) for match in re.finditer(r'删|去掉|不去|换|替换|挪|移到', clause))


def reconcile_edit(original, proposed, message, target_days):
    """An add-only request retains the old complete itinerary, plus new picks."""
    count = added_count(message)
    if count is None or removes_or_moves(message):
        return proposed
    result = proposed.model_copy(deep=True)
    for before, after in zip(original.days, result.days):
        if before.day_index not in target_days:
            continue
        additions = [item for item in after.items if item.kind == 'visit'
            and not any(same_stop(item, old) for old in before.items)]
        # Reuse the original refs/provenance/windows. A regenerated ref must not
        # turn an unchanged place into a supposedly new stop.
        ordered = [item.model_copy(deep=True) for item in before.items]
        # Insert relative to the next retained item in the proposal. Never
        # reorder retained items merely because the model rewrote the whole day.
        for addition in additions:
            position = after.items.index(addition)
            following = next((candidate for candidate in after.items[position+1:]
                if any(same_stop(candidate, old) for old in before.items)), None)
            index = next((i for i, old in enumerate(ordered) if following and same_stop(following, old)), len(ordered))
            ordered.insert(index, addition)
        after.items = ordered
        after.start_time, after.end_time = before.start_time, before.end_time
    return type(proposed).model_validate(result.model_dump(mode='json'))


def validate_edit_effect(original, actual, message, target_days, *, confirmed_choice_ids=None):
    old_visits=[i for d in original.days if d.day_index in target_days for i in d.items if i.kind=='visit']
    new_visits=[i for d in actual.days if d.day_index in target_days for i in d.items if i.kind=='visit']
    withdrawn=[i for i in old_visits if any(i.name.split('(')[0].split('（')[0] in clause and
        any(current_action(message,clause,m.start()) for m in re.finditer(r'去掉|删除|删掉|不去',clause))
        for clause in clauses(message))]
    for item in withdrawn:
        if any(same_stop(item,new) for new in new_visits):
            raise PreviewNeedsInput(f'尚未移除「{item.name}」，原候选保留。请继续确认要删除的地点。',fields=['target_activity'])
    if withdrawn and not re.search(r'换|替换|增加|添加|加上',message):
        retained=[i for i in old_visits if i not in withdrawn]
        if len(new_visits)!=len(retained) or any(not any(same_stop(i,n) for n in new_visits) for i in retained):
            raise PreviewNeedsInput('删除请求不能改换其他地点，原候选保留。',fields=['target_activity'])
    removal = re.search(r'(?:减少|少|删掉|去掉)([一两二三123])(?:站|个景点|处景点)', message)
    if removal:
        n={'一':1,'两':2,'二':2,'三':3,'1':1,'2':2,'3':3}[removal[1]]
        old=[i for d in original.days if d.day_index in target_days for i in d.items if i.kind=='visit']
        new=[i for d in actual.days if d.day_index in target_days for i in d.items if i.kind=='visit']
        if len(new)!=len(old)-n or any(not any(same_stop(i,o) for o in old) for i in new):
            raise PreviewNeedsInput('尚未按要求减少实际景点，原候选保留。请明确要去掉哪一站。',fields=['target_activity'])
    count = added_count(message)
    add_only = count is not None and not removes_or_moves(message)
    if add_only:
        before_count = sum(i.kind == 'visit' for day in original.days if day.day_index in target_days for i in day.items)
        after_count = sum(i.kind == 'visit' for day in actual.days if day.day_index in target_days for i in day.items)
        expected_delta = count * len(target_days) if each_day_add(message) else count
        if after_count != before_count + expected_delta:
            raise PreviewNeedsInput(f'还没有补齐你要增加的{expected_delta}个景点，原候选保留；请指定想加入的地点，或让我继续推荐。')
    for before, after in zip(original.days, actual.days):
        if before.day_index not in target_days:
            continue
        if add_only:
            old_visits = [i for i in before.items if i.kind == 'visit']
            new_visits = [i for i in after.items if i.kind == 'visit']
            if each_day_add(message) and len(new_visits) != len(old_visits) + count:
                raise PreviewNeedsInput(f'第{before.day_index}天还没有补齐你要增加的{count}个景点，原候选保留。')
            if any(not any(same_stop(old, new) for new in new_visits) for old in old_visits):
                raise PreviewNeedsInput('增加景点不能替换原来的地点，原候选已保留。')
        for old in before.items:
            for clause in clauses(message):
                pattern = re.escape(re.sub(r'(?:风景名胜区|风景区|景区)$', '', old.name)) + r'(?:风景名胜区|风景区|景区)?(?:换成|换回|替换为)([^，。；!?！？]+)'
                match = re.search(pattern, clause)
                if not match or not current_action(message, clause, match.start()):
                    continue
                requested = re.sub(r'(?:吧|好吗|可以吗)$', '', match[1]).strip()
                chosen_id = (confirmed_choice_ids or {}).get(requested)
                def matches_requested(new):
                    if new.kind != 'visit':
                        return False
                    if chosen_id is not None:
                        return new.identity_status == 'provider_confirmed' and new.place_id == chosen_id
                    suffix = r'(?:风景名胜区|风景区|景区)$'
                    return re.sub(suffix, '', new.name) == re.sub(suffix, '', requested)
                if any(same_stop(old, new) for new in after.items) or not any(matches_requested(new) for new in after.items):
                    raise PreviewNeedsInput(f'尚未把「{old.name}」替换为「{requested}」，原候选已保留。')
