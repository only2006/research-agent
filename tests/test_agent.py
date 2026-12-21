import asyncio

import pytest
from fastapi.testclient import TestClient

from app import agent, trace
from app.config import REFUSAL
from app.llm import Judge, Plan
from app.main import app


@pytest.fixture(autouse=True)
def local_logs(tmp_path, monkeypatch):
    monkeypatch.setattr(trace, "FILE", tmp_path / "trace.jsonl")


@pytest.mark.parametrize("text", ["无来源", "错误[0]", "错误[3]", "混用[1][x]"])
def test_bad_citations(text):
    assert agent.check_answer(text, 2) == REFUSAL
    assert agent.check_answer("有证据[1][2]", 2) == "有证据[1][2]"


class Search:
    def __init__(self, repeat):
        self.repeat = repeat

    async def search(self, query):
        return [dict(id="same" if self.repeat else query, title="通讯录", text="测试")]


async def collect(repeat=False):
    return [e async for e in agent.events("牵头部门负责人是谁？", "agentic", Search(repeat), None)]


@pytest.mark.parametrize("repeat,hops,reason", [(True, 3, "no_new_info"), (False, 4, "max_hops")])
def test_judge_never_satisfied(monkeypatch, repeat, hops, reason):
    async def ask(llm, log, stage, *args):
        if stage == "plan":
            return Plan(sub_questions=["项目", "部门"])
        assert stage == "judge"
        return Judge(sufficient=False, missing="姓名", next_query=f"人员{log.hops}")

    monkeypatch.setattr(agent, "ask", ask)
    rows = asyncio.run(collect(repeat))
    assert rows[-2]["reason"] == reason and rows[-2]["hops"] == hops
    assert rows[-3]["text"] == REFUSAL


def test_budget(monkeypatch):
    monkeypatch.setattr("app.llm.BUDGET", 1)
    assert asyncio.run(collect())[-2]["reason"] == "BudgetExceeded"


def test_timeout(monkeypatch):
    async def slow(*args):
        await asyncio.sleep(2)
    monkeypatch.setattr(agent, "ask", slow)
    monkeypatch.setattr(agent, "TIMEOUT", 0.01)
    assert asyncio.run(collect())[-2]["reason"] == "TimeoutError"


def test_api(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with TestClient(app) as api:
        assert api.get("/health").json()["ready"] is False
        assert api.post("/research", json={"question":" "}).status_code == 422
        assert api.post("/research", json={"question":"项目"}).status_code == 503
