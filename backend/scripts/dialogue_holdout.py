"""Unseen paraphrases, actual service and providers, same isolated database."""
import asyncio
import sys
import scripts.dialogue_acceptance as acceptance

acceptance.OUT = acceptance.OUT/'holdout'
acceptance.OUT.mkdir(exist_ok=True)
acceptance.CASES = {
    '随意聊天与停止': [
        '周末想一个人待会儿，但我现在不想做决定，也不想被问一堆问题。',
        '嗯，今天先聊到这里，我去睡个午觉。'],
    '兴趣反转': [
        '第一次去南京，南京博物院和玄武湖只能选一个。我爱历史，你会建议哪个？不用安排路线。',
        '我改主意了，这次更想看自然景色，不想进室内，你还会坚持原来的选择吗？'],
    '餐饮硬约束': [
        '我和朋友在成都春熙路，想吃一顿人均80以内的家常菜，不吃辣，别找火锅或串串。给一家候选，没核实菜单别说肯定能吃。',
        '先停在这里，不用再找店了。把你能确认和不能确认的事各说清楚就行。'],
}

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.platform=='win32':asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.argv=[sys.argv[0],'after',*sys.argv[1:]]
    asyncio.run(acceptance.main())
