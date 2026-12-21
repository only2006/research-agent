import asyncio

from app.llm import client
from app.retrieval import Searcher
from scripts.eval_agent import run_one

QUESTIONS = ["公司食堂早餐几点供应？", "广州明天气温多少？", "林雨的手机号是多少？",
             "星云知识库牵头部门负责人的生日是哪天？", "差旅途中宠物托运补贴多少？"]


async def main():
    searcher = Searcher()
    await searcher.build()
    passed = 0
    async with client() as llm:
        for i, question in enumerate(QUESTIONS):
            result = await run_one(dict(id=f"R{i+1}", q=question), "agentic", searcher, llm)
            print(question, result["reason"], result["answer"])
            passed += result["ok"]
    print(passed, "/", len(QUESTIONS))
    return int(passed != len(QUESTIONS))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
