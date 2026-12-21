import json
import os
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict

from app.agent import events
from app.config import ROOT, MODEL
from app.llm import client
from app.retrieval import Searcher, load_docs


@asynccontextmanager
async def lifespan(app):
    app.state.searcher = None
    if os.getenv("DEEPSEEK_API_KEY") and os.getenv("SILICONFLOW_API_KEY"):
        searcher = Searcher()
        await searcher.build()
        app.state.searcher = searcher
        async with client() as llm:
            app.state.llm = llm
            yield
    else:
        yield


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=300)
    mode: Literal["single", "agentic"] = "agentic"


@app.get("/")
def index():
    return FileResponse(ROOT / "static/index.html")


@app.get("/health")
def health():
    return dict(ready=app.state.searcher is not None, model=MODEL, chunks=len(load_docs()))


@app.get("/corpus")
def corpus():
    return load_docs()


@app.post("/research")
async def research(body: Question):
    if not app.state.searcher:
        raise HTTPException(503, "请在 .env 配置两个 API Key 后重启")

    # Starlette 在客户端断开时取消流任务，模型调用与流在同一任务内。
    async def stream():
        async for event in events(body.question, body.mode, app.state.searcher, app.state.llm):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control":"no-cache", "X-Accel-Buffering":"no"})
