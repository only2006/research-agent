import json
import sys
from datetime import datetime
from time import perf_counter
from uuid import uuid4

from app.config import INPUT_PRICE, OUTPUT_PRICE, ROOT

FILE = ROOT / "logs/traces.jsonl"


class Trace:
    def __init__(self):
        self.run_id = uuid4().hex[:12]
        self.start = perf_counter()
        self.tokens = self.hops = self.cost = 0

    def log(self, span, start, prompt=0, completion=0, **extra):
        cost = (prompt * INPUT_PRICE + completion * OUTPUT_PRICE) / 1_000_000
        self.tokens += prompt + completion
        self.cost += cost
        row = dict(run_id=self.run_id, ts=datetime.now().isoformat(timespec="milliseconds"),
                   span=span, hop=self.hops, ms=round((perf_counter()-start)*1000),
                   prompt_tokens=prompt, completion_tokens=completion, cost=cost, **extra)
        FILE.parent.mkdir(exist_ok=True)
        with FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def summary(self, reason):
        return dict(run_id=self.run_id, hops=self.hops, tokens=self.tokens,
                    cost=round(self.cost, 6), ms=round((perf_counter()-self.start)*1000),
                    reason=reason)


if __name__ == "__main__":
    with FILE.open(encoding="utf-8") as f:
        for line in f:
            if json.loads(line)["run_id"] == sys.argv[1]:
                print(line.strip())
