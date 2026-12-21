"""离线重算已保存的结果，不调用模型。"""
import argparse
import json
from statistics import mean

from app.agent import check_answer
from app.config import REFUSAL, ROOT
from app.retrieval import load_docs
from scripts.eval_agent import score, summary


def check(gate):
    cases = json.loads((ROOT / "evalset/multihop.json").read_text("utf-8"))
    ids = {doc["id"] for doc in load_docs()}
    for mode in ("single", "agentic"):
        rows = json.loads((ROOT / f"docs/{mode}.json").read_text("utf-8"))["rows"]
        assert len(rows) == len(cases) == 30
        for row, case in zip(rows, cases):
            assert row["id"] == case["id"] and not row["error"]
            assert 1 <= row["hops"] <= (1 if mode == "single" else 4)
            assert set(row["sources"]) <= ids
            answer = row["answer"]
            assert answer == REFUSAL or check_answer(answer, len(row["sources"])) != REFUSAL
            row["ok"] = score(answer, case["expect"])
        print(summary(rows))
        if mode == "agentic":
            return int(mean(r["ok"] for r in rows if r["id"].startswith("M")) < gate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", type=float, default=0.7)
    raise SystemExit(check(parser.parse_args().gate))
