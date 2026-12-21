import argparse
import asyncio
import json
import math
from statistics import mean

from app.agent import events
from app.config import MODEL, REFUSAL, ROOT
from app.llm import client
from app.retrieval import Searcher


def score(answer, groups):
    text = answer.replace(" ", "").replace(",", "")
    return all(any(word in text for word in group) for group in groups)


async def run_one(case, mode, searcher, llm):
    answer, sources, error = "", [], False
    async for event in events(case["q"], mode, searcher, llm):
        match event["type"]:
            case "delta":
                answer += event["text"]
            case "sources":
                sources = [d["id"] for d in event["sources"]]
            case "trace":
                trace = event
            case "error":
                error = True
    ok = score(answer, case["expect"]) if "expect" in case else answer == REFUSAL
    return dict(id=case["id"], mode=mode, ok=ok and not error, error=error,
                answer=answer, sources=sources, **trace)


def summary(rows):
    parts = []
    for prefix in "MS":
        group = [r for r in rows if r["id"].startswith(prefix)]
        parts.append(f"{sum(r['ok'] for r in group)}/{len(group)}" if group else "-")
    p95 = sorted(r["ms"] for r in rows)[math.ceil(len(rows)*0.95)-1]
    metrics = [mean(r[k] for r in rows) for k in ("hops", "tokens", "cost")]
    return f"| {rows[0]['mode']} | {parts[0]} | {parts[1]} | {metrics[0]:.2f} | {metrics[1]:.0f} | {metrics[2]:.6f} | {p95} |"


async def main(args):
    cases = json.loads((ROOT/"evalset/multihop.json").read_text("utf-8"))[:args.limit]
    modes = ["single", "agentic"] if args.mode == "both" else [args.mode]
    searcher = Searcher()
    await searcher.build()
    sem = asyncio.Semaphore(args.jobs)

    async def test(case):
        async with sem:
            row = await run_one(case, mode, searcher, llm)
            print(mode, row["id"], row["ok"], row["hops"], row["reason"], flush=True)
            return row

    failed = False
    async with client() as llm:
        for mode in modes:
            searcher.queries.clear()
            rows = await asyncio.gather(*(test(case) for case in cases))
            print(summary(rows))
            path = ROOT / "logs" / f"{mode}.json"
            path.write_text(json.dumps(dict(model=MODEL, rows=rows), ensure_ascii=False, indent=2), "utf-8")
            if any(r["error"] for r in rows) or mean(r["ok"] for r in rows) < args.gate:
                failed = True
    return int(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["single", "agentic", "both"], default="both")
    parser.add_argument("--limit", type=int, choices=range(1, 31), default=30)
    parser.add_argument("--gate", type=float, default=0)
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=4)
    raise SystemExit(asyncio.run(main(parser.parse_args())))
