import json
import os
import re
from functools import lru_cache
from hashlib import sha256

import jieba
import numpy as np
from openai import AsyncOpenAI
from rank_bm25 import BM25Okapi

from app.config import ROOT

MODEL = "BAAI/bge-m3"


def tokenize(text):
    return [t for t in jieba.lcut(text.lower()) if re.search(r"\w", t) and t not in "的了是多少谁什么有"]


@lru_cache
def load_docs():
    docs = []
    for path in sorted((ROOT / "corpus").glob("*.md")):
        for i, text in enumerate(path.read_text("utf-8").strip().split("\n\n")[1:], 1):
            docs.append(dict(id=f"{path.name[:2]}-{i}", title=path.stem[3:], text=text))
    return docs


async def embed(texts):
    client = AsyncOpenAI(api_key=os.environ["SILICONFLOW_API_KEY"],
                         base_url="https://api.siliconflow.cn/v1", max_retries=1, timeout=15)
    async with client:
        res = await client.embeddings.create(input=texts, model=MODEL, encoding_format="float")
    matrix = np.array([item.embedding for item in res.data])
    return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)


class Searcher:
    def __init__(self):
        self.docs = load_docs()
        self.texts = [d["title"] + "：" + d["text"] for d in self.docs]
        self.words = [tokenize(t) for t in self.texts]
        self.bm25 = BM25Okapi(self.words)
        self.queries = {}

    async def build(self):
        # 只有几十段，用矩阵直接算余弦；正文变动后重建缓存。
        key = sha256(json.dumps([MODEL, self.texts]).encode()).hexdigest()
        path = ROOT / ".cache" / f"{key}.npy"
        if path.exists():
            self.matrix = np.load(path)
            return
        batches = []
        for start in range(0, len(self.texts), 16):
            batches.append(await embed(self.texts[start:start + 16]))
        self.matrix = np.vstack(batches)
        path.parent.mkdir(exist_ok=True)
        np.save(path, self.matrix)

    async def search(self, query, k=3):
        if query not in self.queries:
            if len(self.queries) >= 256:
                self.queries.clear()
            self.queries[query] = (await embed([query]))[0]
        sim = self.matrix @ self.queries[query]
        tokens = tokenize(query)
        bm = self.bm25.get_scores(tokens)
        fused = {}
        for scores in (bm, sim):
            for rank, i in enumerate(np.argsort(-scores)[:10], 1):
                if scores[i] > 0:
                    fused[i] = fused.get(i, 0) + 1 / (60 + rank)

        def rerank(i):
            matched = set(tokens).intersection(self.words[i])
            coverage = len(matched) / max(len(set(tokens)), 1)
            return fused[i] * 10 + sim[i] + 0.3 * coverage

        order = sorted(fused, key=rerank, reverse=True)
        return [dict(self.docs[i], sim=round(float(sim[i]), 3))
                for i in order if sim[i] >= 0.35][:k]
