import asyncio
import re
from time import perf_counter

from app.config import BUDGET, MAX_HOPS, REFUSAL, TIMEOUT
from app.llm import BudgetExceeded, COMPOSE, JUDGE, PLANNER, Judge, Plan, ask
from app.trace import Trace


def needs_plan(question):
    return bool(re.search(r"牵头|所在部门|按职级|按司龄|对应|叫什么|姓名|分别|共同审批|负责人.{1,8}的|[\u4e00-\u9fa5]的职级", question))


def check_answer(answer, count):
    refs = re.findall(r"\[([0-9]+)\]", answer)
    rest = re.sub(r"\[[0-9]+\]", "", answer)
    if not refs or re.search(r"[\[\]【】]", rest) or REFUSAL in answer:
        return REFUSAL
    if any(not 1 <= int(n) <= count for n in refs):
        return REFUSAL
    return answer


async def research(question, mode, searcher, llm, trace):
    multi = mode == "agentic" and needs_plan(question)
    plan = []
    if multi:
        result = await ask(llm, trace, "plan", PLANNER, question, Plan)
        plan = list(dict.fromkeys(q.strip() for q in result.sub_questions if q.strip() and q.strip() != question))
    yield dict(type="plan", sub_questions=plan)

    query = plan[0] if plan else question
    history, sources = [], {}
    stale = 0
    reason = "single"
    for hop in range(1, MAX_HOPS + 1):
        if trace.tokens + 192 > BUDGET:
            raise BudgetExceeded
        trace.hops = hop
        start = perf_counter()
        history.append(query)
        hits = await searcher.search(query)
        before = len(sources)
        for hit in hits:
            sources.setdefault(hit["id"], dict(hit, hop=hop))
        added = len(sources) - before
        stale = 0 if added else stale + 1
        trace.log("retrieve", start, query=query, ids=[h["id"] for h in hits], added=added)
        yield dict(type="hop", hop=hop, query=query, n_hits=len(hits), added=added)
        context = "\n".join(f"[{n}] {d['title']}：{d['text']}" for n, d in enumerate(sources.values(), 1))
        text = f"问题：{question}\n资料：\n{context}"
        if not multi:
            break
        if stale >= 2:
            reason = "no_new_info"
            break
        result = await ask(llm, trace, "judge", JUDGE,
                           f"{text}\n计划：{plan}\n已查：{history}", Judge)
        trace.log("decision", perf_counter(), **result.model_dump())
        if result.sufficient:
            reason = "sufficient"
            break
        reason = "max_hops"
        candidates = [result.next_query.strip(), *plan]
        query = next((q for q in candidates if q and q not in history), None)
        if not query:
            reason = "no_query"
            break

    yield dict(type="sources", sources=list(sources.values()))
    answer = REFUSAL
    if sources and reason in ("single", "sufficient"):
        raw = await ask(llm, trace, "compose", COMPOSE, text)
        answer = check_answer(raw, len(sources))
        if answer == REFUSAL:
            reason = "refused" if raw == REFUSAL else "invalid_citation"
    elif not sources:
        reason = "no_hits"
    # 校验全部引用后才把内容交给前端。
    for i in range(0, len(answer), 24):
        yield dict(type="delta", text=answer[i:i+24])
    trace.log("stop", perf_counter(), reason=reason)
    yield dict(type="trace", **trace.summary(reason))


async def events(question, mode, searcher, llm):
    trace = Trace()
    trace.log("start", trace.start, mode=mode)
    try:
        async with asyncio.timeout(TIMEOUT):
            async for event in research(question, mode, searcher, llm, trace):
                yield event
        trace.log("finish", trace.start)
    except (asyncio.CancelledError, GeneratorExit):
        trace.log("cancelled", trace.start)
        raise
    except Exception as exc:
        reason = type(exc).__name__
        trace.log("error", trace.start, error=reason)
        if isinstance(exc, BudgetExceeded):
            message = "本次请求已达到 token 预算"
        elif isinstance(exc, TimeoutError) or "Timeout" in reason:
            message = "请求超时，请稍后重试"
        else:
            message = "模型或检索服务异常，请检查配置和日志"
        yield dict(type="error", message=message)
        yield dict(type="trace", **trace.summary(reason))
    yield dict(type="done")
