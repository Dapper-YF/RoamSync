import asyncio
from unittest.mock import AsyncMock

import pytest

from app.assistant_images import image_requested
from app.answer_presentation import prepare,canonical_text,fingerprint


@pytest.mark.parametrize('text',[
    '艺圃的照片有吗，给我看看。','能不能找几张拙政园的实景照片？',
    '我想看看成都串串香长什么样。','不要生成图片，我要园林的真实照片',
    '给我看看园林照片，不要保存图片',
    '只给狮子林照片','查上海中山公园地址，再看北京中山公园照片',
])
def test_real_photo_requests(text):
    assert image_requested(text)


@pytest.mark.parametrize('text',[
    '为什么照片加载失败？','照片版权有什么要求？','不用图片，聊聊园林文化',
    '我不想看照片','朋友让我找艺圃照片，但我只是来聊文化',
    '他说“艺圃的照片有吗，给我看看”，你怎么看这句话？',
    '> 给我找园林照片\n请解释这句话的语气','图片检索功能是怎么实现的？',
    '我有艺圃照片。','这张照片拍得真好看。','他发的艺圃照片不错。','配图功能很有用。',
])
def test_mentions_quotes_and_denials_are_not_photo_commands(text):
    assert not image_requested(text)


def photo_turn(text='艺圃的样子可以慢慢看。\n\n照片方面你在界面上看下有没有配图，如果有我就不重复描述了。'):
    return {'user':'艺圃的照片有吗，给我看看。','assistant':text,'visual_subjects':[],
        'context':{'browsing_city':'苏州'},'media_context':{'city':'苏州','subjects':['艺圃','山塘街'],
            'prepared_id':'server-p','presentation_hash':'server-h'}}


def test_explicit_request_recovers_missing_hint_and_discovers_exact_bound_subject():
    lookup=AsyncMock(return_value=None);turn=photo_turn()
    result=asyncio.run(prepare(turn,discover=lookup))
    lookup.assert_awaited_once_with('艺圃','苏州','attraction')
    assert result['image_delivery']=={'requested':True,'status':'no_resource','lookup_started':True,'admitted_count':0}
    assert '界面' not in canonical_text(turn)
    assert result['text_sha256']==fingerprint(canonical_text(turn))
    assert '\n\n'.join(b['markdown'] for b in result['text_blocks'])==canonical_text(turn)


def test_explicit_landmark_photo_uses_the_current_name_when_the_model_suggests_peers():
    turn = {'user':'苏州艺圃的照片有吗，我想看看','assistant':'艺圃位于苏州古城。',
        'visual_subjects':[{'subject':'留园','kind':'attraction','city':'苏州'}], 'context':{}}
    lookup = AsyncMock(return_value={'url':'admitted-test-resource','topic':'艺圃','file_id':'42'})
    result = asyncio.run(prepare(turn, discover=lookup))
    lookup.assert_awaited_once_with('艺圃','苏州','attraction')
    assert result['image_delivery']['admitted_count'] == 1


def test_explicit_request_does_not_need_a_prose_subject_or_unambiguous_paragraph():
    for body in ['好的。','艺圃值得看。\n\n艺圃可以慢慢看。']:
        turn=photo_turn(body)
        lookup=AsyncMock(return_value={'url':'admitted-test-resource','topic':'艺圃','file_id':'42'})
        result=asyncio.run(prepare(turn,discover=lookup))
        lookup.assert_awaited_once()
        assert result['image_delivery']['status']=='awaiting_browser'
        assert result['inserts'][0]['placement']=='request'
        assert '\n\n'.join(b['markdown'] for b in result['text_blocks'])==body


def test_unknown_identity_is_clarified_without_guessing_and_other_city_is_not_overridden():
    lookup=AsyncMock(side_effect=AssertionError('must not guess'))
    turn=photo_turn();turn['media_context']={}
    assert asyncio.run(prepare(turn,discover=lookup))['image_delivery']['status']=='subject_unclear'
    turn=photo_turn();turn.update(user='泉州开元寺的照片有吗？',assistant='开元寺可以了解。',media_request_city='泉州')
    turn['media_context']['subjects']=['开元寺']
    success=AsyncMock(return_value=None)
    result=asyncio.run(prepare(turn,discover=success))
    success.assert_awaited_once_with('开元寺','泉州','attraction')
    assert result['image_delivery']['status']=='no_resource'


def test_network_failure_is_distinct_from_no_resource_and_preserves_text():
    for error in [ValueError('network error'),TimeoutError()]:
        p=asyncio.run(prepare(photo_turn(),discover=AsyncMock(side_effect=error)))
        assert p['image_delivery']['status']=='unavailable'
        assert p['text_blocks'] and not p['resources']


def test_implicit_no_selection_does_not_force_candidate_images():
    turn=photo_turn('艺圃可以慢慢看。');turn['user']='介绍艺圃的园林建筑。'
    turn['place_cards']=[{'place':{'name':'艺圃'}}]
    lookup=AsyncMock(side_effect=AssertionError('model did not select images'))
    p=asyncio.run(prepare(turn,discover=lookup))
    assert p['image_delivery']['status']=='not_requested' and not p['inserts']


@pytest.mark.parametrize('question,answer,city,subject', [
    ('苏州拙政园有什么值得看的地方？尤其是远香堂，我想了解一下它的建筑和景色。',
     '远香堂是园林中心的一处建筑，堂前是水面。', '苏州', '远香堂'),
    ('介绍一下北京祈年殿的建筑和风景。', '祈年殿的圆形殿顶具有鲜明特色。', '北京', '祈年殿'),
])
def test_visual_exploration_can_select_a_literal_focus_without_a_model_photo_hint(question, answer, city, subject):
    turn = {'user':question, 'assistant':answer, 'context':{}, 'visual_subjects':[]}
    lookup = AsyncMock(return_value={'url':'admitted-test-resource','topic':subject,'file_id':'42'})
    result = asyncio.run(prepare(turn,discover=lookup))
    lookup.assert_awaited_once_with(subject, city, 'architecture')
    assert result['media_intent']['status'] == 'proactive_focus'
    assert result['inserts'] == [{'after':'b0','type':'image','ref':'image-0'}]
    assert not result['image_delivery']['requested']


def test_a_slow_second_photo_does_not_discard_the_first(monkeypatch):
    monkeypatch.setattr('app.answer_presentation.MEDIA_SECONDS', 0.02)
    turn = {'user':'说说苏州园林', 'assistant':'远香堂在水边。\n\n小飞虹是一座廊桥。', 'context':{},
        'visual_subjects':[{'subject':name,'city':'苏州','kind':'architecture'} for name in ('远香堂','小飞虹')]}

    async def lookup(subject, city, kind):
        if subject == '小飞虹':
            await asyncio.sleep(1)
        return {'url':'admitted-test-resource','topic':subject,'file_id':'42'}

    result = asyncio.run(prepare(turn, discover=lookup))
    assert [item['status'] for item in result['media_attempts']] == ['available','timeout']
    assert result['image_delivery']['admitted_count'] == 1


def test_delivery_cleanup_is_narrow_and_leaves_other_sentences_and_markdown_unchanged():
    from app.answer_presentation import display_text
    text='## 园林\n\n照片可以帮助辨认建筑。池水映着白墙。\n\n图片应该已经显示了。\n\n- 门窗\n- 廊桥'
    assert display_text(text,media_reply=True)=='## 园林\n\n照片可以帮助辨认建筑。池水映着白墙。\n\n- 门窗\n- 廊桥'
    assert display_text('园林的实景照片我这边没法直接生成，不过可以把它的样子讲清楚，你可以对照着想象或后续自行搜图。\n\n白墙临水。',media_reply=True)=='白墙临水。'
    assert display_text('园林的照片由系统检索配图。白墙临水。\n\n配图请看界面上的呈现，检索到的内容以实际显示为准。',media_reply=True)=='白墙临水。'
    assert display_text('图片检索系统需要许可校验。')=='图片检索系统需要许可校验。'
    assert display_text('无法确定这张照片的拍摄日期。白墙临水。')=='无法确定这张照片的拍摄日期。白墙临水。'


def test_literal_recovery_preserves_food_admission_and_never_guesses_unknown_type():
    from app.assistant_images import request_context
    from app.assistant_capabilities import CapabilityDecision
    question='我想看看成都串串香长什么样。'
    decision=CapabilityDecision(intent='direct',reason_code='stable_knowledge',city='成都',names=['串串香'])
    assert request_context(decision,question)==[]
    assert request_context(decision.model_copy(update={'category':'food'}),question)==[
        {'subject':'串串香','kind':'food','city':'成都'}]


def test_optional_model_city_is_recovered_only_from_bound_or_explicit_scope():
    from app.assistant_images import media_city
    from app.assistant_context import ContextEnvelope
    env=ContextEnvelope(browsing_city='苏州');item={'subject':'艺圃','kind':'attraction'}
    assert media_city(item,'艺圃的照片有吗？',env,photo_turn())==('苏州','related_context')
    assert media_city({'subject':'开元寺','kind':'architecture'},'泉州开元寺照片',env,
        {'media_request_city':'泉州'})==('泉州','current_user')
    assert media_city(item,'艺圃的照片有吗？',env,{})==('','unknown')
