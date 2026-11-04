"""Learn only the speaker's own explicitly expressed, reusable interests."""
import re
from datetime import UTC, datetime
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from app.requirement_language import current_user_evidence_reason
from .contracts import TravelPreferences
from .service import preferences

ALIASES = {"拍照":"摄影", "拍照片":"摄影", "听音乐":"音乐", "听现场音乐":"音乐", "看展":"展览", "逛博物馆":"博物馆",
           "爬山":"登山", "吃当地菜":"地方美食", "尝当地菜":"地方美食"}
TOPICS = set(ALIASES) | set(ALIASES.values()) | set("摄影 音乐 建筑 历史 古建筑 老街 古镇 美食 咖啡 茶馆 茶文化 徒步 自然 山水 骑行 阅读 书店 园林 戏曲 美术 美术馆".split())
PREDICATE = r"(不再喜欢|不太喜欢|不喜欢|不爱|喜欢|爱好|偏爱|偏好|热爱|爱)"
def interest_changes(message):
    if re.search(r"不要记|别记|不要保存|别保存|不要收集|不想记录", message):
        return []
    changes = []
    for part in re.split(r"[，,。；;！!？?\n]", message):
        clause = part.strip()
        if current_user_evidence_reason(message, clause) or re.search(r"[？?]", message) or re.search(r"这次|这趟|此次|这回|今天|这几天|只在", clause):
            continue
        match = re.fullmatch(r"(?:而|不过|但)?我(?:个人|本人)?(?:平时|一直|一向|通常|特别|最|也|很|更|比较|真的|非常)*" + PREDICATE + r"(.+?)(?:了)?", clause)
        if not match:
            continue
        for term in re.split(r"[、和与及]|还有|以及", match[2]):
            term = term.strip()
            if term in TOPICS:
                changes.append((ALIASES.get(term, term), not match[1].startswith("不")))
    return changes

async def capture_chat_interests(db, owner, message):
    changes = interest_changes(message)
    if not changes or not isinstance(owner, str) or not owner.strip() or len(owner)>200:
        return
    insert = sqlite_insert if db.bind.dialect.name == "sqlite" else pg_insert
    now = datetime.now(UTC)
    await db.execute(insert(preferences).values(owner_id=owner, payload=TravelPreferences().model_dump(mode="json"),
        updated_at=now).on_conflict_do_nothing(index_elements=[preferences.c.owner_id]))
    row = await db.scalar(select(preferences.c.payload).where(preferences.c.owner_id==owner).with_for_update())
    value = TravelPreferences.model_validate(row)
    interests = list(value.interests)
    for term, add in changes:
        if not add and term in interests: interests.remove(term)
        elif add and term not in interests and len(interests)<8: interests.append(term)
    if interests != value.interests:
        value.interests = interests
        await db.execute(preferences.update().where(preferences.c.owner_id==owner).values(payload=value.model_dump(mode="json"), updated_at=now))
