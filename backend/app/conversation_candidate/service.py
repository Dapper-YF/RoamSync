"""Prepare outside transactions; publish draft and presentation in one CAS."""
import asyncio
import re
from datetime import UTC, datetime, time, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select, update

from app.database import AssistantSession
from app.drafts.contracts import Draft, DraftCreate
from app.drafts.repository import drafts
from app.draft_promotion.contracts import PreviewRequest, PromotionError, ConfirmRequest
from app.draft_promotion.preparation import prepare, bind_hashes
from app.draft_promotion.repository import prepared_plans
from app.requirements import capture_explicit_requirements
from .commands import validate_command, apply_patches, literal_minutes, explicit_interval, quoted_clocks
from .presentation import candidate_presentation
from .binding import conditions_hash
from .schedule_evidence import DEFAULT_DAY_BOUNDS, normalize_period_clocks, project_breaks, visit_interval
from .sources import shared_visit_duration, source_registry, visit_duration_groups
from .windows import WINDOW_TERMS, align_window_kind, break_clauses, is_location_free_window, meal_or_rest_interval, scoped_break_source


def candidate_action(action, owner, topic):
    return bool(action and action.get("kind") == "itinerary_candidate_v2"
        and action.get("owner_id") == owner and action.get("topic_id") == topic)


class CandidateBindingError(ValueError):
    code = 'candidate_binding_changed'


def check_displayed_candidate(action, displayed, owner, topic):
    """Null means the browser saw no candidate; omission is legacy compatibility."""
    current = action.get('presentation') if candidate_action(action, owner, topic) else None
    if displayed is None and current is None:
        return
    if displayed is not None and current is not None and all(
        current.get(key) == value for key, value in displayed.model_dump(mode='json').items()
    ):
        return
    raise CandidateBindingError('页面展示的候选已经变化，本次未执行修改。请重新读取当前对话，核对候选后再发送。')


async def current_draft(port, action, topic):
    """Resolve the published version, never silently edit a newer Draft."""
    if not candidate_action(action, getattr(port, "owner", None), topic):
        return None
    from app.drafts.repository import DraftError
    view = action.get('presentation') or {}
    error = '当前候选与工作方案的版本不一致或已不可用，本次未执行修改。请重新打开对应草稿核对后继续。'
    try:
        identity = UUID(view['draft_id'])
        version = view['draft_version']
        if type(version) is not int or version < 1:
            raise ValueError('invalid version')
        draft = await asyncio.to_thread(port.draft_repository.get, port.owner, identity)
    except (KeyError, TypeError, ValueError, DraftError) as exc:
        raise CandidateBindingError(error) from exc
    if draft.id != identity or draft.version != version or draft.status != 'active':
        raise CandidateBindingError(error)
    return draft


def proposed_name_matches(name, reference, city, source):
    from types import SimpleNamespace
    from app.assistant_research import requested_place_matches
    from .place_resolution import address_qualified_title, provider_title_matches
    base = name
    decorated = address_qualified_title(name, source)
    if decorated:
        base, address = decorated
        if address not in source or address not in (reference.get("address") or ""):
            return False
    if provider_title_matches(base, reference, city):
        return True
    return requested_place_matches(SimpleNamespace(name=reference.get("name", ""), aliases=reference.get('aliases', [])), base, city)


def user_place_name(name, city, source):
    """Recover literal user wording from a model-rendered venue title.

    This recovers the search term, never establishes provider identity.
    """
    from .place_resolution import literal_provider_title
    if literal := literal_provider_title(name, source):
        return literal
    for prefix in (city.removesuffix('市') + '市', city.removesuffix('市')):
        if prefix and name.startswith(prefix):
            literal = name[len(prefix):]
            if len(literal) >= 2 and (source_name := literal_provider_title(literal, source)):
                return source_name
    return name


def bind_verified_budget(plan, total_budget_fen):
    """Bind a new proposal to the already verified total, not model metadata.

    This is not a budget parser. The caller must supply the amount returned by
    approved_tool_decision's current-user/scoped-memory evidence validation.
    A model-invented daily cap is not a user constraint; discard it rather than
    asking the user to repeat an already accepted total.
    """
    result = plan.model_copy(deep=True)
    bounds = result.schedule_constraints
    bounds.total_budget_fen = total_budget_fen
    bounds.daily_budget_fen = None
    return result


async def resolve_plan(plan, city, port, history, message, source_refs=None, *, allow_suggestions=False, proposal_source=None, trusted_plan=None, resolved_choices=None, verified_day_modes=None, verified_day_windows=None, choice_binding=None, defer_unverified_suggestions=False, confirmed_choice_ids=None, replacement_refs=None):
    """Never trust model UUIDs or a category result's ranking as identity."""
    from app.place_content.contracts import SearchQuery
    from app.assistant_research import requested_place_matches
    data = plan.model_dump(mode="json")
    spans = source_registry(history, message)
    source_refs = source_refs or {}
    if not set(source_refs) <= {item.item_ref for day in plan.days for item in day.items}:
        raise ValueError('候选来源引用含有未知活动。')
    known = [card["place"] for turn in history for card in turn.get("place_cards", [])]
    trusted_items = {item.item_ref: item for day in trusted_plan.days for item in day.items
        if item.identity_status == 'provider_confirmed' and item.place_id} if trusted_plan else {}
    trusted_timing = {item.item_ref: item for day in trusted_plan.days for item in day.items
        if item.duration_source == 'user_explicit'} if trusted_plan else {}
    user_texts = [*(turn.get("user", "") for turn in history), message]
    source = "\n".join(user_texts)
    has_free_time_request = bool(re.search(WINDOW_TERMS['free_window'], source))
    timing_groups = {text: tuple(visit_duration_groups(text)) for text in user_texts}
    active_refs = {item['item_ref'] for day in data['days'] for item in day['items']}
    # A user may select a venue without specifying any dwell time. For a
    # newly delegated plan the planner owns the allocation in that case.
    # Existing edits retain their stored provenance and strict checks.
    planner_owns_durations = (allow_suggestions and trusted_plan is None
        and not literal_minutes(source) and not quoted_clocks(normalize_period_clocks(source))
        and not re.search(r'分钟|小时|钟头|刻钟', source))
    from .transport_edit import explicit_day_modes
    current_modes = explicit_day_modes(message, {day.day_index for day in plan.days})
    from .window_edit import requested_windows
    window_base = (trusted_plan or plan).model_copy(deep=True)
    if trusted_plan is None:
        for day in window_base.days:
            day.start_time = day.end_time = None
    current_windows, _ = requested_windows(window_base, message)
    for day in data["days"]:
        day_date = plan.schedule_constraints.start_date + timedelta(days=day['day_index'] - 1)
        if replacement_refs is not None and not any(item['item_ref'] in replacement_refs for item in day['items']):
            continue
        mode = day['transport_mode']
        previous_day = next((d for d in trusted_plan.days if d.day_index == day['day_index']), None) if trusted_plan else None
        verified_mode = (verified_day_modes or {}).get(day['day_index'], current_modes.get(day['day_index']))
        if mode is not None and mode != plan.schedule_constraints.transport_mode and not (
                previous_day and previous_day.transport_mode == mode or verified_mode == mode):
            raise ValueError(f"第{day['day_index']}天交通没有对应的明确要求，请确认后再调整。")
        if not day['items'] or (not any(i['kind'] == 'visit' for i in day['items']) and
                any(i['selection_origin'] == 'assistant_proposal' for i in day['items'])):
            raise ValueError(f"第{day['day_index']}天还没有实际活动建议，请补齐候选；尚未保存。")
        # Repeating the global bounds is semantically identical, not a separate
        # daily override unsupported by the formal preferences owner.
        schedule = data["schedule_constraints"]
        pair = tuple(time.fromisoformat(day[key]) if day[key] else None for key in ('start_time', 'end_time'))
        verified_window = (verified_day_windows or {}).get(day['day_index'], current_windows.get(day['day_index']))
        retained_window = previous_day and pair == (previous_day.start_time, previous_day.end_time)
        requested_window = verified_window and pair == (verified_window['start_time'], verified_window['end_time'])
        if replacement_refs is None and ((day["start_time"] == schedule["daily_start_time"] and day["end_time"] == schedule["daily_end_time"])
            or not (retained_window or requested_window)):
            day["start_time"] = day["end_time"] = None
        if allow_suggestions and trusted_plan is None and not has_free_time_request:
            # Unscheduled capacity is already implicit in the gaps between
            # visits. A generated placeholder cannot become a user constraint.
            day['items'] = [item for item in day['items'] if not (
                item['kind'] == 'free_window' and item['selection_origin'] == 'user_explicit'
                and is_location_free_window(item['name'])
            )]
        # Bind explicit dates and quantities before inspecting model evidence
        # hints. A scalar clock or duration from a different item has no role
        # in verifying these user-owned obligations.
        timing = {}
        for item in day['items']:
            if item['kind'] != 'visit' or item['selection_origin'] != 'user_explicit':
                continue
            if replacement_refs is not None and item['item_ref'] not in replacement_refs:
                continue
            item['name'] = user_place_name(item['name'], city, source)
            fixed = visit_interval(item['name'], message, day['day_index'], day_date)
            if fixed:
                quote, start, end = fixed
                minutes = end.hour * 60 + end.minute - start.hour * 60 - start.minute
                timing[item['item_ref']] = (quote, minutes, start.isoformat(), end.isoformat())
            else:
                shared = shared_visit_duration(item['name'], history if trusted_plan is None else [], message,
                                               groups=timing_groups, day_index=day['day_index'], day_date=day_date)
                if shared and not explicit_interval(normalize_period_clocks(item['source_quote']), item['start_time'], item['end_time']):
                    timing[item['item_ref']] = (*shared, None, None)
            if item['item_ref'] in timing:
                quote, minutes, start, end = timing[item['item_ref']]
                item.update(source_quote=quote, duration_source='user_explicit',
                            duration_minutes=minutes, start_time=start, end_time=end)
        bound_breaks = project_breaks(day, day_date, message, active_refs) if replacement_refs is None else set()
        for item in day["items"]:
            if replacement_refs is not None and item['item_ref'] not in replacement_refs:
                continue
            stored_break_quote = None
            if planner_owns_durations and item['duration_minutes'] is not None:
                item['duration_source'] = 'planning_allocation'
            proposed = item["selection_origin"] == "assistant_proposal"
            if not proposed and item['kind'] in {'visit', 'optional'}:
                item['name'] = user_place_name(item['name'], city, source)
            if proposed and not allow_suggestions:
                raise ValueError("尚未获得提出新地点候选的请求。")
            from .sources import named_user_clauses
            if proposed and item.get('kind')=='optional' and not named_user_clauses(item['name'],history,message):
                # Only an assistant backup with no user-assigned place/time can
                # become an unscheduled optional window. User choices are kept.
                for key in ('place_id','provider_place_id','start_time','end_time','duration_minutes'):
                    item[key]=None
                item.update(identity_status='unknown',source_quote=proposal_source or message)
                continue
            if proposed:
                # This is the server-validated delegation, not a model-authored
                # claim that the user selected this newly proposed place.
                prior = trusted_timing.get(item['item_ref'])
                timing_fields = ('kind','name','selection_origin','duration_source','duration_minutes','start_time','end_time')
                retained_timing = prior and all(item[key] == prior.model_dump(mode='json')[key] for key in timing_fields)
                # A named venue is an activity, never a location-free meal or
                # rest window that bypasses identity and route verification.
                generic_window = is_location_free_window(item['name'])
                generic_break = generic_window and item['kind'] in {'meal', 'rest'}
                if generic_break:
                    if trusted_plan and item['duration_source']=='user_explicit' and item['source_quote'] not in message:
                        tied_to_prior = prior or any(old.kind in {'meal','rest'} and old.source_quote==item['source_quote']
                            for old in trusted_timing.values())
                        if tied_to_prior and not retained_timing:
                            raise ValueError('候选的指定时长无法绑定对应活动原话，尚未应用。')
                        if retained_timing:
                            stored_break_quote = prior.source_quote
                    break_quote = scoped_break_source(item['source_quote'], user_texts, day['day_index'], day_date)
                    has_literal_duration = bool(break_quote and (
                        len(literal_minutes(break_quote)) == 1 or meal_or_rest_interval(break_quote, day['day_index'], day_date)))
                else:
                    has_literal_duration = (item['duration_source'] == 'user_explicit'
                        and literal_minutes(item['source_quote']) == [item['duration_minutes']])
                literal_window_duration = generic_window and item['source_quote'] in source and has_literal_duration
                # Selection of a generic window and its user-stated duration
                # have separate provenance. Do not replace a verified hour of
                # rest with the objectless preview-authorization clause.
                if retained_timing:
                    item['source_quote'] = prior.source_quote
                elif not literal_window_duration:
                    item['source_quote'] = proposal_source or message
                else:
                    item['duration_source'] = 'user_explicit'
                if item['kind'] in {'meal','rest','free_window'} and not generic_window:
                    item.update(kind='visit',start_time=None,end_time=None)
            # Preserve an explicitly chosen canonical scenic name even if the
            # model abbreviated it. The complete suffix must exist in user text.
            if item['name'] + '景区' in source:
                item['name'] += '景区'
            item.update(place_id=None, provider_place_id=None, identity_status="unknown")
            bound_visit = timing.get(item['item_ref'])
            if item['item_ref'] in source_refs and not proposed:
                bound = spans.get(source_refs[item['item_ref']])
                if bound is None:
                    raise ValueError('候选来源片段已失效，请重新生成。')
                base = re.split(r'[（(]', item['name'])[0]
                if item['kind'] == 'visit' and not bound_visit and base not in bound and base.removesuffix('景区') not in bound:
                    raise ValueError('候选来源片段未包含对应地点。')
                if not bound_visit and item['item_ref'] not in bound_breaks:
                    item['source_quote'] = bound
            if item["source_quote"] and item["source_quote"] not in source:
                raise ValueError("候选条件无法绑定用户原话，请重新说明该项要求。")
            if item['kind'] == 'blank_day':
                from .windows import explicit_blank_day
                if not explicit_blank_day(item['source_quote'], day['day_index'], len(data['days'])):
                    raise ValueError('整天留白需要对应日期的明确要求，半天休息或否定表达不能清空全天。')
            generic_break = item['kind'] in {'meal', 'rest'} and is_location_free_window(item['name'])
            if generic_break and (not proposed or item['duration_source'] == 'user_explicit'):
                break_quote = scoped_break_source(item['source_quote'], user_texts, day['day_index'], day_date)
                if not break_quote:
                    raise ValueError('候选窗口缺少对应类型的用户原话。')
                item['source_quote'] = break_quote
            align_window_kind(item)
            quote = normalize_period_clocks(item['source_quote'])
            clock_interval = (meal_or_rest_interval(item['source_quote'], day['day_index'], day_date)
                if item['kind'] in {'meal', 'rest'} and (not proposed or item['duration_source'] == 'user_explicit') else None)
            if clock_interval:
                start, finish = clock_interval
                item.update(start_time=time(*divmod(start, 60)), end_time=time(*divmod(finish, 60)),
                    duration_minutes=finish - start, duration_source='user_explicit')
            interval = clock_interval is not None or (not generic_break and explicit_interval(quote, item['start_time'], item['end_time']))
            kind_terms = {**WINDOW_TERMS, 'blank_day': r'留白|空白|休息|自由活动|(?:不|不要|不用)安排'}
            proposed_capacity = (item['kind'] == 'free_window' and item['duration_source'] == 'planning_allocation'
                and explicit_interval(item['source_quote'], schedule['daily_start_time'], schedule['daily_end_time']))
            if item['kind'] == 'free_window' and re.search(WINDOW_TERMS['meal'], item['name']) and re.search(WINDOW_TERMS['meal'], item['source_quote']):
                kind_terms = {**kind_terms, 'free_window': WINDOW_TERMS['meal']}
            if item['kind'] in kind_terms and not proposed and not proposed_capacity and not re.search(kind_terms[item['kind']], item['source_quote']):
                raise ValueError('候选窗口缺少对应类型的用户原话。')
            local = [q for q in re.split(r'[，,。；;!?！？\n]', item['source_quote']) if
                (re.split(r'[（(]', item['name'])[0].removesuffix('景区') in q if item['kind'] == 'visit'
                 else re.search(kind_terms.get(item['kind'], r'.'), q))]
            measured = literal_minutes('，'.join(local))
            if item['kind'] in {'meal', 'rest'} and is_location_free_window(item['name']):
                measured = (literal_minutes('，'.join(break_clauses(item['source_quote'], day['day_index'], day_date)))
                    if not proposed or item['duration_source'] == 'user_explicit' else [])
                if len(measured) == 1 and clock_interval is None:
                    # A generic window only uses the duration from its scoped
                    # user clause. Model clocks cannot override that duration.
                    item.update(start_time=None, end_time=None, duration_minutes=measured[0], duration_source='user_explicit')
            if bound_visit:
                measured = [bound_visit[1]]
            if item['kind']=='visit':
                # A model-owned allocation label cannot erase an explicit
                # target duration elsewhere in the user's actual request.
                from .sources import named_user_clauses
                from app.requirement_language import current_user_evidence_reason
                current_clauses=[q for q in named_user_clauses(item['name'],[],message)
                    if current_user_evidence_reason(message,q) is None and not re.search(r'是否|吗|会怎样|合适|够不够',q)
                    and (not re.search(r'路线|步行|驾车|交通|车程|排队',q) or re.search(r'停留|游玩|参观|游览|逛',q))]
                required=literal_minutes('，'.join(current_clauses))
                if required and required != [item['duration_minutes']]:
                    raise ValueError('候选停留时长与该地点本次明确要求不一致，尚未应用。')
            if item['duration_source'] == 'user_explicit' and measured != [item['duration_minutes']] and not interval:
                raise ValueError('候选的指定时长无法绑定对应活动原话，尚未应用。')
            if item['kind'] in kind_terms and len(measured) == 1 and item['duration_minutes'] != measured[0]:
                raise ValueError('候选窗口时长与用户要求不一致。')
            if stored_break_quote is not None:
                item['source_quote'] = stored_break_quote
            if item["kind"] not in {"visit", "optional"}:
                continue
            refs = [p for p in known if p.get("city", "").removesuffix("市") == city.removesuffix("市") and
                proposed_name_matches(item["name"], p, city, source)]
            retained = trusted_items.get(item['item_ref'])
            if retained and retained.name == item['name'] and retained.kind == item['kind']:
                refs = [{'place_id': str(retained.place_id), 'name': retained.name, 'city': city}]
            from .place_resolution import address_qualified_title
            decorated = address_qualified_title(item["name"], source)
            query = decorated[0] if decorated else item["name"]
            if proposed:
                # Recommendations carry activities in prose; search only the
                # venue part, then show the provider's actual full name/address.
                query = re.split(r'及|以及|与|、|附近|周边|[·/／]',query)[0]
                query = re.sub(r'(?:漫步|散步|喝茶|游览|参观|吃小吃)$','',query)
            traceable = query in source and (not decorated or decorated[1] in source)
            from app.assistant_capabilities import _non_authorizing_context
            from app.flexible_creation import declared_place_choice
            mention = query.removesuffix("景区")
            relevant = [turn.get('user','') for turn in history if mention in turn.get('user','')]
            choice_text = message if mention in message else (relevant[-1] if relevant else message)
            polarity = declared_place_choice(mention, choice_text, item["source_quote"])
            if polarity == "excluded" or polarity == "optional" and item["kind"] == "visit":
                raise ValueError(f"「{query}」本轮被排除或仅作备选，不能从讨论内容提升为已安排活动。")
            if mention in message and _non_authorizing_context(message, mention, start=message.rfind(mention)):
                raise ValueError(f"本轮没有确认安排「{query}」，不会从旧讨论恢复它。请明确本次要去的地点。")
            if not traceable and not refs and not proposed:
                raise ValueError(f"候选中的「{item['name']}」还没有对应已确认的地点，原安排未变。请先确认这处地点。")
            # Model-allocated visit clocks are not an explicit appointment. Let
            # the existing preparer schedule duration/order with real route time.
            if not interval:
                item["start_time"] = item["end_time"] = None
            from .place_choices import selected_place_ref
            chosen_ref = selected_place_ref(query, city, history, message, choice_binding)
            if chosen_ref:
                refs = [chosen_ref]
            elif resolved_choices and query in resolved_choices:
                refs = [ref for ref in known if ref['place_id'] == resolved_choices[query]]
            candidates = {}
            for ref in refs:
                place = await port.service.get_place(UUID(ref["place_id"]), allow_stale=False)
                if (place.ref.place_id == UUID(ref["place_id"]) and place.city
                    and place.city.removesuffix("市") == city.removesuffix("市") and place.name == ref["name"]):
                    candidates[place.ref.place_id] = place
            if (chosen_ref or resolved_choices and query in resolved_choices) and not candidates:
                raise ValueError("所选地点已无法核实，请重新选择；不会替换为其他同名地点。")
            if not candidates:
                found = await port.service.search(SearchQuery(query=query, city=city, page_size=12))
                exact = [p for p in found.items if p.city and p.city.removesuffix("市") == city.removesuffix("市")
                    and proposed_name_matches(item["name"], p.model_dump(mode="json"), city, source)]
                if proposed and not exact:
                    short_query=re.sub(r'(?:风景名胜区|风景区|景区|古街|老街|步行街)$','',query)
                    exact = [p for p in found.items if p.city and p.city.removesuffix('市') == city.removesuffix('市')
                        and p.category in {'attraction','food'} and p.name==short_query]
                # A literal address supplied by the user can disambiguate equal names.
                addressed = [p for p in exact if p.address and p.address in source]
                for place in addressed or exact:
                    candidates[place.ref.place_id] = place
                if not candidates and item['kind'] == 'visit':
                    # Search ranking and partial name overlap are useful to ask
                    # the user, but never establish the requested POI's identity.
                    local_query = query.removeprefix(city.removesuffix('市')).removeprefix('市') if query.startswith(city.removesuffix('市')) else query
                    alternatives = [p for p in found.items if p.category == 'attraction'
                        and p.city and p.city.removesuffix('市') == city.removesuffix('市')
                        and (query in p.name or (len(p.name) >= 3 and p.name in query)
                            or (not proposed and len(local_query) >= 3 and local_query in p.name))
                        and p.identity_status == 'provider_identity'
                        and p.source.freshness == 'fresh' and p.source.expires_at > datetime.now(UTC)]
                    if alternatives:
                        if proposed:
                            # A delegated suggestion may select a real venue
                            # returned by search. Publish its canonical name;
                            # never apply this fallback to a user-chosen place.
                            candidates.update((place.ref.place_id, place) for place in alternatives)
                        else:
                            from .place_choices import PlaceChoiceRequired
                            raise PlaceChoiceRequired(query, alternatives[:5], message)
            if len(candidates)>1:
                from .place_resolution import prefer_visit_venues
                candidates = prefer_visit_venues(candidates)
            if len(candidates)>1 and not proposed:
                from .place_choices import named_address_choice
                candidates = named_address_choice(query, candidates, history, message)
            if len(candidates)>1 and proposed:
                # A delegated recommendation selects a real option to propose;
                # it does not claim to resolve an ambiguous user-selected venue.
                chosen = next((p for p in candidates.values() if p.name == query), next(iter(candidates.values())))
                candidates = {chosen.ref.place_id: chosen}
            if len(candidates)>1:
                options='；'.join(f'{p.name}（{p.district or p.city}，{p.address or "地址未提供"}）'
                    for p in candidates.values())
                from .place_choices import PlaceChoiceRequired
                raise PlaceChoiceRequired(query, list(candidates.values()), message)
            if len(candidates) == 1:
                place = next(iter(candidates.values()))
                if place.identity_status == "provider_identity" and place.source.freshness == "fresh" and place.source.expires_at > datetime.now(UTC):
                    item.update(place_id=str(place.ref.place_id), provider_place_id=place.ref.external_ref.provider_place_id,
                        identity_status="provider_confirmed", name=place.name)
                    acknowledged = chosen_ref['place_id'] if chosen_ref else (resolved_choices or {}).get(query)
                    if confirmed_choice_ids is not None and acknowledged == str(place.ref.place_id):
                        confirmed_choice_ids[query] = place.ref.place_id
            if item['kind'] == 'visit' and item['identity_status'] != 'provider_confirmed':
                if (defer_unverified_suggestions and proposed and not retained and not chosen_ref
                    and not (resolved_choices and query in resolved_choices)
                    and item['duration_source'] == 'planning_allocation'
                    and not named_user_clauses(mention, history, message)):
                    # Keep the failed lookup as preparation evidence. The
                    # proposal-only repair may replace it before publication.
                    continue
                from app.planning_continuation import PreviewNeedsInput
                raise PreviewNeedsInput(f'暂时没有核实到「{query}」的地点信息。请提供更完整的名称或地址，或告诉我替换这个地点，我会继续生成行程。')
    return type(plan).model_validate(data)


async def build_candidate(command, decision, message, history, envelope, port, old, *, today, base_presentation=None, previous_preparation=None, schedule_revision=None, _corrected=False):
    from app.planning_continuation import generation_authorization, candidate_adjustment_source, PreviewNeedsInput
    authorization = generation_authorization(command, message, envelope, history)
    adjustment=candidate_adjustment_source(envelope,history,message) if command.action=='generate' and not schedule_revision else None
    from .edit_scope import candidate_edit, protected_field_days
    refresh_only=old is not None and command.action=='generate' and candidate_edit(message).refresh_only
    if refresh_only: adjustment=message
    target_days=set()
    confirmed_choice_ids = {}
    transport_only = False
    window_only = False
    window_changes = {}
    default_window = default_mode = False
    source = "\n".join([*(turn.get("user", "") for turn in history), message])
    if adjustment:
        if re.search(r'(?:不去|换掉|删除|替换|去掉)?(?:这个|那个)(?:景点|地点)?[^。\n]{0,10}(?:换|删|不去)',message) and old is not None:
            names=[item.name for day in old.plan.days for item in day.items if item.kind=='visit']
            if len(names)>1 and not any(name in message for name in names):
                from app.planning_continuation import PreviewNeedsInput
                raise PreviewNeedsInput('你想替换哪个地点？告诉我地点名称，我会更新行程卡。')
        pending=envelope.conversation_memory.get('pending_generation') or {}
        if (old is None or old.saved or pending.get('draft_id')!=str(old.id)
            or pending.get('draft_version')!=old.version):
            raise ValueError('调整所依据的候选版本已经变化，尚未更新或保存。请读取当前候选后再调整。')
    if schedule_revision:
        if old is None or old.saved or command.action != 'generate':
            raise CandidateBindingError('行程版本已经变化，请重新查看日程。')
        revised = old.model_copy(deep=True, update={'plan': schedule_revision.plan, 'version': old.version + 1})
    elif command.action == "modify":
        from .commands import PlaceReplacement
        if old is None or old.saved:
            raise ValueError("当前没有可调整的未保存候选，请先生成一份安排。")
        pending = envelope.conversation_memory.get('pending_generation') or {}
        if envelope._continuation_request and (pending.get('draft_id'), pending.get('draft_version')) != (str(old.id), old.version):
            raise CandidateBindingError('调整所依据的候选版本已经变化，请查看当前版本。')
        city = (envelope.conversation_memory.get("slots", {}).get("city") or {}).get("value")
        if city and city.removesuffix("市") != old.city.removesuffix("市"):
            raise ValueError("目的地已经变化，请先为新目的地生成候选，旧地点调整未生效。")
        revised = old.model_copy(deep=True)
        revised.plan = apply_patches(old.plan, command, authorization)
        replacements = {patch.item_ref for patch in command.patches if isinstance(patch, PlaceReplacement)}
        if base_presentation:
            from .local_edits import protected_visits
            if protected_visits(base_presentation, authorization) & {patch.item_ref for patch in command.patches}:
                raise PreviewNeedsInput('你同时要求调整并保留同一站，请确认要改哪一处。', fields=['target_activity'])
        if replacements:
            revised.plan = await resolve_plan(revised.plan, old.city, port, history, message,
                trusted_plan=old.plan, replacement_refs=replacements, choice_binding=envelope.place_choice,
                resolved_choices=(pending.get('place_question') or {}).get('resolved') if envelope._continuation_request else None)
        before_items = {item.item_ref:item for day in old.plan.days for item in day.items}
        for day in revised.plan.days:
            for item in day.items:
                original = before_items[item.item_ref]
                if item.item_ref in replacements and item.place_id == original.place_id:
                    raise PreviewNeedsInput(f'「{item.name}」已经在这一个位置，请选择另一处地点。', fields=['target_activity'])
        if all(item.place_id == before_items[item.item_ref].place_id
            and item.duration_minutes == before_items[item.item_ref].duration_minutes
            for day in revised.plan.days for item in day.items):
            raise PreviewNeedsInput('目标时长已经是当前值。', fields=['target_activity'])
        revised.version += 1
    elif command.action == "generate":
        from app.assistant_operation import approved_tool_decision, CreationProposal
        plan = command.plan
        source_refs = command.source_refs
        if plan is None or plan.schema_version != 2:
            raise ValueError("尚未生成可核对的完整候选，请重试；没有创建旅行。")
        from app.companion_state import destination_from_text
        declared_city=destination_from_text(command.source_quote,planning_authorized=True) if authorization == message else None
        if declared_city and decision.city and declared_city.removesuffix('市')!=decision.city.removesuffix('市'):
            raise ValueError('候选目的地与本次原话的目的地不一致，尚未生成或保存；请重新生成候选。')
        city = (decision.city or (decision.creation.destination if decision.creation else '')
            or (envelope.conversation_memory.get("slots", {}).get("city") or {}).get("value", "")
            or envelope.browsing_city or destination_from_text(message, planning_authorized=True) or '')
        # V2 is the one operation. Adapt it to the existing date/budget evidence
        # guard without asking the model to repeat the same creation metadata.
        adapter = decision.model_copy(update={"authorization_quote": command.source_quote if authorization == message else message,
            "creation": CreationProposal(destination=city, start_date=plan.schedule_constraints.start_date,
                end_date=plan.schedule_constraints.start_date + timedelta(days=len(plan.days)-1),
                total_budget_fen=plan.schedule_constraints.total_budget_fen)})
        if adjustment:
            if refresh_only:
                plan=old.plan.model_copy(deep=True)
                source_refs={}
            from app.assistant_service import ToolDecision
            from .repair import same_schedule, preserve_user_items
            # This is the same owner/topic/version-checked preview. Its verified
            # frame is not re-extracted from an elliptical preference sentence.
            from .transport_edit import transport_plan
            edit = candidate_edit(adjustment)
            requested_mode, transport_only = edit.mode, edit.transport_only
            available_days = {day.day_index for day in old.plan.days}
            target_days = edit.days(adjustment, available_days)
            from .window_edit import requested_windows, apply_windows
            window_changes, window_only = requested_windows(old.plan, adjustment, parsed=(edit.windows, edit.window_only))
            if not target_days:
                from app.planning_continuation import PreviewNeedsInput
                raise PreviewNeedsInput('你提到的日期需要保持原样，请说明要调整哪一天。')
            if not target_days <= available_days:
                raise ValueError('这份行程没有你提到的那一天，请确认要调整第几天。')
            if not set(window_changes) <= target_days:
                raise ValueError('时间修改涉及要求保持原样的日期，请确认要调整哪一天。')
            if not edit.mode_days <= target_days:
                raise ValueError('交通修改涉及要求保持原样的日期，请确认要调整哪一天。')
            mode_days = edit.mode_days or target_days
            if requested_mode and mode_days & protected_field_days(adjustment, available_days, {'交通', '交通方式', '路线'}):
                raise ValueError('同一天同时要求改交通和保持不变，请确认要调整的日期。')
            transport_frame = transport_plan(old.plan, requested_mode, mode_days) if requested_mode else old.plan
            if transport_only or window_only:
                # The model is not delegated a fresh choice of stops here.
                # Reuse exact stored items and let preparation refresh routes.
                plan = transport_frame.model_copy(deep=True)
                source_refs = {}
            # The current literal request owns the mode and day scope. A model
            # may repeat it globally, but cannot extend it to unrequested days.
            if requested_mode:
                plan = plan.model_copy(deep=True)
                plan.schedule_constraints.transport_mode = transport_frame.schedule_constraints.transport_mode
            if (not same_schedule(plan.schedule_constraints,transport_frame.schedule_constraints)
                or [day.day_index for day in plan.days]!=[day.day_index for day in old.plan.days]):
                raise ValueError('这次仅调整景点数量或节奏，原城市、日期、预算、指定活动、预约和留白必须保留，尚未应用。')
            # A literal day-scoped request cannot rewrite other candidate days.
            if target_days:
                plan=plan.model_copy(deep=True)
                plan.days=[day if day.day_index in target_days else old.plan.days[day.day_index-1].model_copy(deep=True) for day in plan.days]
                for day, framed in zip(plan.days, transport_frame.days):
                    day.transport_mode = framed.transport_mode
                live_refs={item.item_ref for day in plan.days for item in day.items}
                source_refs={ref:span for ref,span in source_refs.items() if ref in live_refs}
            from .edit_effect import reconcile_edit
            plan=reconcile_edit(old.plan,plan,adjustment,target_days)
            live_refs={item.item_ref for day in plan.days for item in day.items}
            source_refs={ref:span for ref,span in source_refs.items() if ref in live_refs}
            plan=preserve_user_items(old.plan,plan,adjustment)
            plan=apply_windows(old.plan,plan,window_changes)
            retained_refs={item.item_ref for day in old.plan.days for item in day.items
                if item.selection_origin=='user_explicit'}
            source_refs={ref:span for ref,span in source_refs.items() if ref not in retained_refs}
            active_city=(envelope.conversation_memory.get('slots',{}).get('city') or {}).get('value')
            if active_city and active_city.removesuffix('市')!=old.city.removesuffix('市'):
                raise ValueError('目的地已变化，不能用另一城市的候选承接本次调整。')
            tool=ToolDecision(tool='create_trip',reply='准备调整当前候选。',destination=old.city,
                start_date=old.plan.schedule_constraints.start_date,
                end_date=old.plan.schedule_constraints.start_date+timedelta(days=len(old.plan.days)-1),
                total_budget_fen=old.plan.schedule_constraints.total_budget_fen,
                preferences='\n'.join(dict.fromkeys([old.requirements,adjustment])),planning_request=message)
        else:
            from app.assistant_recovery import unresolved_budget
            blocker = unresolved_budget(envelope, history)
            if blocker:
                raise blocker
            tool = approved_tool_decision(adapter, message, envelope, today=today)
        if tool.tool != "create_trip":
            from app.planning_continuation import PreviewNeedsInput
            raise PreviewNeedsInput(tool.reply, fields=['trip_details'])
        if plan.schedule_constraints.start_date != tool.start_date or len(plan.days) != (tool.end_date-tool.start_date).days + 1:
            raise ValueError(f"已确认{tool.start_date.isoformat()}至{tool.end_date.isoformat()}、共{(tool.end_date-tool.start_date).days+1}天；这次候选日期或天数与此不一致，尚未应用，请按已确认条件重新生成候选。")
        bounds = plan.schedule_constraints
        from .schedule_evidence import trip_window
        pending = envelope.conversation_memory.get('pending_generation') or {}
        question = pending.get('waiting_question') or pending.get('blocker') or {}
        if (not adjustment and pending.get('place_question') and envelope._continuation_request
            and pending.get('message_id') == question.get('message_id') and authorization == pending['request']):
            # A direct answer to the first place question belongs on the selected
            # stop. The draft's trip brief still describes the original journey.
            if tool.preferences.endswith(message):
                tool = tool.model_copy(update={'preferences':tool.preferences.removesuffix(message) + authorization})
        answering_window = bool(envelope._continuation_request and 'daily_window' in question.get('missing_fields', []))
        window = trip_window(message, history, answering_window=answering_window,
                             continuing=bool(envelope._continuation_request))
        default_window = not adjustment and not window and not answering_window
        if not adjustment and (window or default_window):
            start, end = tuple(time(*clock) for clock in window[0]) if window else DEFAULT_DAY_BOUNDS
            if end <= start:
                from app.planning_continuation import PreviewNeedsInput
                raise PreviewNeedsInput("这段游玩时间跨天或结束早于开始，请确认每天的起止时间。", fields=['daily_window'])
            bounds = bounds.model_copy(update={'daily_start_time':start, 'daily_end_time':end})
            plan = plan.model_copy(update={'schedule_constraints':bounds})
        # An adjustment has already passed exact old-schedule equality and
        # owner/topic/version binding above. Its stored verified window remains
        # evidence even when today's edit does not repeat yesterday's clocks.
        if not window and not default_window and not adjustment:
            from app.planning_continuation import PreviewNeedsInput
            raise PreviewNeedsInput("请明确每天可安排的开始和结束时间；景点预约或闭馆时刻不能代替你的游玩窗口。", fields=['daily_window'])
        if bounds.max_walking_minutes is not None:
            from .walking_evidence import bind_walking_limit
            plan = bind_walking_limit(plan, tool.preferences)
            bounds = plan.schedule_constraints
        from app.travel_language import TRANSPORT_WORDS
        from .edit_scope import clauses, current_action
        declared_modes = {mode for mode, pattern in TRANSPORT_WORDS.items()
            if any(current_action(text, clause, match.start()) for text in [*(t.get('user','') for t in history), message]
                for clause in clauses(text) for match in re.finditer(pattern, clause))}
        default_mode = bounds.transport_mode == 'walk' and not re.search('|'.join(TRANSPORT_WORDS.values()), source)
        if bounds.transport_mode not in TRANSPORT_WORDS or (not adjustment and bounds.transport_mode not in declared_modes and not default_mode):
            from app.planning_continuation import PreviewNeedsInput
            raise PreviewNeedsInput("景点之间打算步行、坐车还是乘公共交通？我需要据此核对路程。", fields=['transport_mode'])
        if not adjustment:
            plan = bind_verified_budget(plan, tool.total_budget_fen)
        derived_daily = max(1, tool.total_budget_fen // len(plan.days)) if tool.total_budget_fen else None
        if (plan.schedule_constraints.total_budget_fen != tool.total_budget_fen
            or plan.schedule_constraints.daily_budget_fen not in {None,derived_daily}):
            # This is an execution inconsistency, not evidence that the user
            # failed to give an amount or a lodging/transport coverage choice.
            raise ValueError("候选费用约束与已确认条件不一致，本次候选未发布。")
        revised = Draft(id=uuid4(), **DraftCreate(city=tool.destination, title=f"{tool.destination} · 旅行候选",
            day_count=len(plan.days), requirements=tool.preferences).model_dump(), schema_version=2,
            version=1, status="active", saved=False, plan=None, runs=[], updated_at=datetime.now(UTC))
        revised.plan = await resolve_plan(plan, revised.city, port, history, message, source_refs, allow_suggestions=True, proposal_source=authorization,
            trusted_plan=old.plan if adjustment and old is not None else None,
            verified_day_modes={d.day_index: d.transport_mode or transport_frame.schedule_constraints.transport_mode for d in transport_frame.days} if adjustment else None,
            verified_day_windows=window_changes if adjustment else None,
            choice_binding=envelope.place_choice,
            confirmed_choice_ids=confirmed_choice_ids,
            resolved_choices=(pending.get('place_question') or {}).get('resolved') if envelope._continuation_request else None,
            defer_unverified_suggestions=old is None and not adjustment)
        if not adjustment:
            from .repair import remove_duplicate_suggestions
            remove_duplicate_suggestions(revised.plan, authorization)
        if adjustment:
            # Re-resolving proposals must not reattribute protected-day sources
            # to today's edit request. Those days are the exact old plan units.
            revised.plan.days=[day if day.day_index in target_days else old.plan.days[day.day_index-1].model_copy(deep=True)
                for day in revised.plan.days]
            revised.id=old.id
            revised.version=old.version+1
        else:
            revised.requirement_records = capture_explicit_requirements([], authorization,
                scope={"kind": "draft", "draft_id": str(revised.id), "city": revised.city},
                source_ref=f"draft:{revised.id}:create", force=True)
    else:
        raise ValueError("该命令不能生成候选。")
    from app.draft_requirement_bridge import merge_candidate_requirements
    prior = old if old is not None and old.id == revised.id else revised
    revised.requirement_records = merge_candidate_requirements(prior, envelope)
    revised.updated_at = datetime.now(UTC)
    preserved, preserved_window_ends = None, None
    if schedule_revision or command.action == 'modify' or (adjustment and old is not None and base_presentation):
        if (not base_presentation or base_presentation.get('draft_id') != str(old.id)
            or base_presentation.get('draft_version') != old.version):
            raise ValueError('候选展示版本已变化，请刷新当前候选再修改。')
        protected_dates = {(old.plan.schedule_constraints.start_date + timedelta(days=day.day_index - 1)).isoformat()
            for day in old.plan.days if day.day_index not in target_days}
        from .edit_scope import clauses, current_action
        from .window_edit import KEEP_LIST
        kept = [clause for clause in clauses(adjustment or '') if re.fullmatch(KEEP_LIST, clause)
            and current_action(adjustment, clause, 0)]
        keep_meals = any('午餐' in clause for clause in kept)
        keep_breaks = any('留白' in clause for clause in kept)
        preserved = {item['ref']: time.fromisoformat(item['start_time'])
            for key in ('stops','windows') for item in base_presentation.get(key, [])
            if item.get('start_time') and (
                (schedule_revision and item['ref'] not in schedule_revision.changed_refs)
                or (not schedule_revision and command.action == 'modify' and item['ref'] not in replacements)
                or (not schedule_revision and command.action != 'modify' and item['day_date'] in protected_dates)
                or window_only and ((keep_meals and (item.get('kind') == 'meal' or item.get('label') == '午餐休息'))
                    or (keep_breaks and item.get('kind') in {'rest','free_window','blank_day'})))}
        preserved_window_ends = {window['ref']: time.fromisoformat(window['end_time'])
            for window in base_presentation.get('windows', [])
            if window['ref'] in preserved and window.get('end_time')}
    from .repair import validate_daily_visit_count
    def quantity_failure():
        try:
            validate_daily_visit_count(revised.plan,source if command.action=='generate' else message)
        except ValueError as exc:
            return str(exc)
        return ''
    quantity_error=quantity_failure()
    if previous_preparation is not None and (old is None or previous_preparation.draft_id != old.id
        or previous_preparation.draft_version != old.version
        or previous_preparation.prepared_hash != (base_presentation or {}).get('prepared_hash')):
        raise CandidateBindingError('行程的路线依据已改变，请重新查看当前候选。')
    preparation_options = {}
    if previous_preparation is not None:
        preparation_options['previous_preparation'] = previous_preparation
    if command.action == 'modify' and replacements:
        preparation_options['earliest_starts'] = {stop['ref']:time.fromisoformat(stop['start_time'])
            for stop in base_presentation.get('stops', []) if stop['ref'] in replacements and stop.get('start_time')}
    prepared = await prepare(revised, PreviewRequest(expected_version=revised.version,
        start_date=revised.plan.schedule_constraints.start_date), port.service, preserved_starts=preserved,
        preserved_window_ends=preserved_window_ends, **preparation_options)
    if quantity_error:
        prepared.coverage.blockers.append(quantity_error)
        bind_hashes(prepared)
    if command.action=='generate' and not schedule_revision and not _corrected and not transport_only and not window_only and any(
        item.selection_origin=='assistant_proposal' for day in revised.plan.days for item in day.items):
        from .repair import optional_break_to_remove, proposal_to_remove
        reduced=[]
        for _ in range(sum(len(day.items) for day in revised.plan.days)):
            removable = optional_break_to_remove(revised.plan, prepared, source) or proposal_to_remove(
                revised.plan, prepared, source, default_walk=default_mode)
            if not removable:break
            if target_days and any(day.day_index not in target_days and any(item.item_ref==removable for item in day.items) for day in revised.plan.days):
                break
            revised.plan=revised.plan.model_copy(deep=True)
            for day in revised.plan.days:
                reduced.extend(item.name for item in day.items if item.item_ref==removable)
                day.items=[item for item in day.items if item.item_ref!=removable]
            prepared=await prepare(revised,PreviewRequest(expected_version=revised.version,
                start_date=revised.plan.schedule_constraints.start_date),port.service,preserved_starts=preserved,
                preserved_window_ends=preserved_window_ends)
        if reduced:
            prepared.coverage.missing.append('核对地点身份、路段与每日时间后，未排入无法核实或放不下的建议：'+ '、'.join(reduced)+'。')
            bind_hashes(prepared)
        long_walk = default_mode and any(leg.route.duration_seconds>45*60 for leg in prepared.routes)
        timing_failure = prepared.coverage.blockers and all('超出每日可用时间' in value or '缺少有效真实路线' in value or '重复出现' in value
            for value in prepared.coverage.blockers)
        unverified_suggestion = old is None and not adjustment and any(
            item.kind == 'visit' and item.identity_status != 'provider_confirmed'
            for day in revised.plan.days for item in day.items)
        if timing_failure or long_walk or quantity_error or unverified_suggestion:
            from .repair import repair_proposals
            from app.assistant_reliability import record_failure
            try:
                corrected=await repair_proposals(revised.plan,prepared,source)
                next_command=command.model_copy(update={'plan':corrected,'source_refs':{}})
                return await build_candidate(next_command,decision,message,history,envelope,port,old,
                    today=today,base_presentation=base_presentation,_corrected=True)
            except Exception as exc:
                record_failure('candidate_correction',exc)
                if unverified_suggestion:
                    prepared.coverage.missing.append('部分由助手推荐的地点暂时无法核实，候选还不能保存。')
                elif long_walk:
                    prepared.coverage.missing.append('这几个地点之间步行较远，可以回复“改成公交”或“改成自驾”，我会按新的交通方式重新安排。')
                else:
                    prepared.coverage.missing.append('部分地点在当天排不下，请告诉我优先保留哪个地点。')
                bind_hashes(prepared)
    quantity_error=quantity_failure()
    if quantity_error and quantity_error not in prepared.coverage.blockers:
        prepared.coverage.blockers.append(quantity_error)
        bind_hashes(prepared)
    if command.action == 'generate' and (default_window or default_mode):
        assumptions = []
        if default_window:
            assumptions.append('未指定每日时段，暂按09:00—18:00提出候选')
        if default_mode:
            assumptions.append('未指定交通，暂按步行核验')
        prepared.coverage.missing.append('；'.join(assumptions) + '，可继续调整。')
        bind_hashes(prepared)
    if old is not None and command.action == "modify":
        before = {item.item_ref: item for day in old.plan.days for item in day.items}
        prepared.change_summary = [f"{item.name}：{before[item.item_ref].duration_minutes} → {item.duration_minutes}分钟"
            + ("（本次规划建议，可继续调整）" if item.duration_source == "planning_allocation" else "（按你指定的时长调整）")
            for day in revised.plan.days for item in day.items if item.item_ref in before
            and item.duration_minutes != before[item.item_ref].duration_minutes]
        prepared.change_summary.extend(f"{before[item.item_ref].name}换为{item.name}"
            for day in revised.plan.days for item in day.items if item.item_ref in replacements)
        bind_hashes(prepared)
    if adjustment and old is not None:
        changes=[]
        for before,after in zip(old.plan.days,revised.plan.days):
            old_names={item.name for item in before.items if item.kind=='visit'}
            new_names={item.name for item in after.items if item.kind=='visit'}
            added=sorted(new_names-old_names);removed=sorted(old_names-new_names)
            if added:changes.append(f'第{after.day_index}天新增：'+ '、'.join(added))
            if removed:changes.append(f'第{after.day_index}天移除：'+ '、'.join(removed))
            before_window = (before.start_time or old.plan.schedule_constraints.daily_start_time,
                before.end_time or old.plan.schedule_constraints.daily_end_time)
            after_window = (after.start_time or revised.plan.schedule_constraints.daily_start_time,
                after.end_time or revised.plan.schedule_constraints.daily_end_time)
            if before_window != after_window:
                changes.append(f'第{after.day_index}天可用时间改为' + '—'.join(t.strftime('%H:%M') for t in after_window))
            if before.transport_mode != after.transport_mode and target_days != {day.day_index for day in old.plan.days}:
                labels={'walk':'步行','driving':'驾车','transit':'公共交通'}
                mode=after.transport_mode or revised.plan.schedule_constraints.transport_mode
                changes.append(f'第{after.day_index}天交通改为'+labels[mode])
        if old.plan.schedule_constraints.transport_mode!=revised.plan.schedule_constraints.transport_mode:
            labels={'walk':'步行','driving':'驾车','transit':'公共交通'}
            changes.append('交通改为'+labels.get(revised.plan.schedule_constraints.transport_mode,revised.plan.schedule_constraints.transport_mode))
        prepared.change_summary=changes
        bind_hashes(prepared)
    if command.action=='generate' and default_mode and any(leg.route.duration_seconds>45*60 for leg in prepared.routes):
        # A measured long leg is advice, not a new user-imposed feasibility cap.
        prepared.change_summary.append('部分地点之间步行较远；可以回复“改成公交”或“改成自驾”，重新安排交通和时间。')
        bind_hashes(prepared)
    if len(prepared.requirements) > 2000:
        prepared.coverage.blockers.append("要求超过正式偏好支持的2000字，请缩短后重新准备。")
        bind_hashes(prepared)
    if adjustment and old is not None:
        from .edit_effect import validate_edit_effect
        validate_edit_effect(old.plan,revised.plan,adjustment,target_days,confirmed_choice_ids=confirmed_choice_ids)
        if adjustment != message and 'target_activity' in (envelope.conversation_memory.get('pending_generation',{}).get('blocker',{}).get('missing_fields') or []):
            from .edit_effect import same_stop
            from .dialogue import venue_mentioned
            chosen=[i for d in old.plan.days if d.day_index in target_days for i in d.items
                if i.kind=='visit' and venue_mentioned(i.name,message)]
            if len(chosen)==1 and re.search(r'减少|删|去掉',adjustment) and any(same_stop(chosen[0],i) for d in revised.plan.days for i in d.items if i.kind=='visit'):
                from app.planning_continuation import PreviewNeedsInput
                raise PreviewNeedsInput('尚未删除你选择的地点，原候选保留。',fields=['target_activity'])

    if old is not None and adjustment and base_presentation:
        proposed_view=candidate_presentation(prepared)
        protected_dates={old.plan.schedule_constraints.start_date.fromordinal(old.plan.schedule_constraints.start_date.toordinal()+d.day_index-1).isoformat()
            for d in old.plan.days if d.day_index not in target_days}
        if any([x for x in proposed_view.get(k,[]) if x.get('day_date') in protected_dates] !=
               [x for x in base_presentation.get(k,[]) if x.get('day_date') in protected_dates] for k in ('stops','windows','routes')):
            from app.planning_continuation import PreviewNeedsInput
            raise PreviewNeedsInput('受保护日期的展示内容发生变化，本次没有发布修改。请先核对原候选。',fields=['protected_day'])
        if not refresh_only and all(proposed_view.get(k)==base_presentation.get(k) for k in ('stops','windows','routes','constraints','day_constraints')):
            from app.planning_continuation import PreviewNeedsInput
            raise PreviewNeedsInput('这次尚未产生实际行程变更，原候选保持不变。请明确要调整的地点或时段。',fields=['target_activity'])
    return revised, prepared


async def publish_candidate(db, *, owner, session_id, signature, topic, message_id, message, envelope, draft, prepared, old=None,read_bundle=None):
    from app.assistant_research import snapshot_signature
    await db.rollback()
    # Existing draft is locked before the conversation, consistent with Accept.
    if old is not None:
        found = (await db.execute(select(drafts.c.version).where(drafts.c.id == str(old.id),
            drafts.c.owner_id == owner).with_for_update())).scalar_one_or_none()
        if found != old.version:
            raise ValueError("候选已有新版本，刚才的修改未生效。")
    row = await db.scalar(select(AssistantSession).where(AssistantSession.id == session_id)
        .with_for_update().execution_options(populate_existing=True))
    if row is None or snapshot_signature(row) != signature:
        await db.rollback()
        raise ValueError("对话已有新决定，刚才的候选未发布。")
    values = dict(version=draft.version, snapshot=draft.model_dump(mode="json"))
    if old is None:
        await db.execute(drafts.insert().values(id=str(draft.id), owner_id=owner, **values))
    else:
        await db.execute(update(drafts).where(drafts.c.id == str(draft.id), drafts.c.owner_id == owner,
            drafts.c.version == old.version).values(**values))
    await db.execute(prepared_plans.insert().values(id=str(prepared.id), owner_id=owner, snapshot=prepared.model_dump(mode="json")))
    view = candidate_presentation(prepared)
    previous=(row.pending_action or {}).get('presentation',{})
    def counts(value):
        return {day:sum(s['day_date']==day for s in value.get('stops',[]))
            for day in sorted({s['day_date'] for s in value.get('stops',[])})}
    activity_counts={'before':counts(previous) if previous.get('draft_id')==view['draft_id'] else None,'after':counts(view)}
    from .presentation import candidate_reply
    row.pending_action = {"id": str(uuid4()), "kind": "itinerary_candidate_v2", "owner_id": owner,
        "topic_id": topic, "conditions_hash": conditions_hash(envelope), "presentation": view}
    row.messages = [*row.messages, {"id": str(message_id), "user": message, "assistant": candidate_reply(view)+
        ('\n\n同时查询：\n'+read_bundle['assistant'] if read_bundle else ''),
        **({key:read_bundle[key] for key in ('read_tools','place_cards') if key in read_bundle} if read_bundle else {}),
        "context": envelope.model_dump(mode="json"), "tool": "reply", "run_id": None,
        "dialogue_status": "pending",
        "task_outcome": {"kind":"preview_ready" if view.get('stage') == 'ready' else 'preview_blocked',
            "write_result":"preview_published", "draft_id":str(draft.id), "draft_version":draft.version,
            "saved":False,"activity_counts":activity_counts}}]
    await db.commit()
    return row


async def decide_candidate(service, owner, session_id, payload, *, user_message=None):
    """UI and natural language use this exact same authority and writer."""
    if not payload.accept:
        async with service.sessions() as db, db.begin():
            row = await db.scalar(select(AssistantSession).where(AssistantSession.id == session_id).with_for_update())
            action = row.pending_action if row else None
            view = (action or {}).get("presentation", {})
            if (not action or action.get("owner_id") != owner or action.get("kind") != "itinerary_candidate_v2"
                or any(view.get(key) != str(getattr(payload, key)) for key in ("prepared_id", "prepared_hash", "presentation_hash"))):
                raise PromotionError("candidate_publication_changed", "候选已变化，请刷新后重试。")
            row.pending_action = None
            row.messages = [*row.messages, {"id": str(payload.request_id), "user": user_message or "放弃这份候选", "assistant": "已撤回这份候选，尚未创建旅行。"}]
            return row
    operation = await service.confirm_atomic(owner, ConfirmRequest(request_id=payload.request_id,
        prepared_id=payload.prepared_id, prepared_hash=payload.prepared_hash, action="create_and_adopt",
        confirmation="创建并采用当前方案"), session_id=session_id, presentation_hash=payload.presentation_hash, user_message=user_message)
    result = await service.resume(owner, operation.id)
    if result.status != "applied":
        raise PromotionError("candidate_save_incomplete", result.error or "保存未完成，请重新准备并确认。")
    async with service.sessions() as db:
        return await db.get(AssistantSession, session_id)

async def refresh_candidate(db, service, owner, session_id, payload):
    """Refresh the visible proposal with real provider checks; no model rewrite or adoption."""
    from app.assistant_sessions import owned_session
    from app.assistant_context import ContextEnvelope
    from app.assistant_research import snapshot_signature
    from app.draft_promotion.repository import get_prepared
    from .binding import row_conditions_hash
    row=await owned_session(db,session_id,owner)
    action=row.pending_action or {}
    view=action.get("presentation") or {}
    if any(m.get("id")==str(payload.request_id) for m in row.messages):return row
    if (action.get("kind")!="itinerary_candidate_v2" or action.get("owner_id")!=owner
        or view.get("trip_id") or any(view.get(k)!=str(getattr(payload,k)) for k in ("prepared_id","prepared_hash","presentation_hash"))
        or action.get("conditions_hash")!=row_conditions_hash(row,action.get("topic_id"))):
        raise ValueError("当前方案或旅行条件已经变化，请先在对话中完成调整。")
    previous=await get_prepared(db,owner,payload.prepared_id)
    draft=await asyncio.to_thread(service.drafts.get,owner,previous.draft_id)
    if draft.version!=previous.draft_version:raise ValueError("草稿已有新版本，请刷新后核对。")
    context=next((m["context"] for m in reversed(row.messages) if (m.get("context")or{}).get("topic_id")==action["topic_id"]),None)
    if not context:raise ValueError("这份方案的对话条件暂不可读取。")
    envelope=ContextEnvelope.model_validate(context)
    if envelope.conversation_memory.get("pending_generation"):
        raise ValueError("还有未完成的行程修改，请先在原对话完成调整。")
    signature=snapshot_signature(row)
    revised=draft.model_copy(update={"version":draft.version+1,"updated_at":datetime.now(UTC)},deep=True)
    request=previous.constraints.model_copy(update={"expected_version":revised.version,"operation_id":None})
    await db.rollback()
    prepared=await prepare(revised,request,service.places)
    result=await publish_candidate(db,owner=owner,session_id=session_id,signature=signature,topic=action["topic_id"],
        message_id=payload.request_id,message="重新核对当前候选，保留原安排，暂不保存。",envelope=envelope,
        draft=revised,prepared=prepared,old=draft)
    # No additional explanation model is needed for this deterministic refresh.
    for message in result.messages:
        if message.get("id")==str(payload.request_id):message["dialogue_status"]="complete"
    from sqlalchemy.orm.attributes import flag_modified
    flag_modified(result,"messages")
    await db.commit()
    return result
