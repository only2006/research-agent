# 南岸知识库

一个面向内部制度和项目资料的多跳检索服务。它会先拆分问题，再按轮次检索，判断证据是否足够，最后生成带来源编号的答案。

[观看演示视频（1 分 21 秒，1080P）](https://github.com/only2006/research-agent/releases/tag/demo-v1)

## 能做什么

- 混合检索：BM25 关键词 + BGE-M3 向量相似度 + RRF 融合
- 多跳循环：规划、检索、充分性判断、答案生成
- 保护机制：最多 4 跳、token 预算、连续两轮无新增信息自动停止、请求超时
- 服务接口：FastAPI SSE，前端可以看到每一轮的查询和新增资料
- 过程记录：`logs/traces.jsonl` 保存 run、hop、来源、token、成本和停止原因
- 评测脚本：同一题集比较单轮和多跳，准确率低于门槛时返回非零退出码

## 运行

```powershell
uv sync
Copy-Item .env.example .env
# 在 .env 填入 DEEPSEEK_API_KEY 和 SILICONFLOW_API_KEY
uv run uvicorn app.main:app --reload
```

浏览器打开 `http://127.0.0.1:8000`。接口文档在 `/docs`，健康检查在 `/health`。

## 评测

```powershell
uv run python -m scripts.eval_agent --mode both --limit 30 --jobs 2 --gate 0.7
```

本地一次完整运行的结果：

| 模式 | 多跳题 | 单跳题 | 平均 hop | 平均 token | 平均成本（元） | P95 延迟 |
|---|---:|---:|---:|---:|---:|---:|
| single | 8/20 | 10/10 | 1.00 | 260 | 0.000640 | 1195 ms |
| agentic | 19/20 | 10/10 | 1.87 | 1014 | 0.002632 | 4501 ms |

这组跨文档题的关键词命中率从 40% 提升到 95%，全组平均生成模型估算费用约为单轮的 4.1 倍。简单事实经规则分流后直接走单轮。语料和人员均为虚构。详见[评测与失败分析](docs/eval.md)。

```mermaid
flowchart TD
  Q[提问] --> R{需要组合信息?}
  R -->|否| S[一次检索] --> C[生成和引用检查]
  R -->|是| P[拆分子问题] --> B{预算足够?}
  B -->|否| E[停止并记录]
  B -->|是| H[混合检索和去重] --> J{证据充分?}
  J -->|是| C
  J -->|否| L{达到4跳 / 连续两轮无新增 / 无后续查询?}
  L -->|是| F[拒答]
  L -->|否| B
```

查询单次轨迹：`uv run python -m app.trace 运行编号`。SSE 实时推送检索进度；回答在完整校验编号后分段发送，不是模型逐 token 直出。

推送时运行离线测试和历史结果重算，不会调用付费接口。手动触发 Actions 需要先配置两个同名仓库 Secrets，在线检查前 10 道多跳题。低于 70% 或有接口异常时失败。

## 目录

```text
app/        服务、检索、Agent 循环、trace
corpus/     10 篇互相引用的 Markdown 资料
evalset/    20 道多跳题 + 10 道单跳题
scripts/    评测和门禁脚本
static/     简单的查询界面
```

## 已知限制

- 问题会发送给 SiliconFlow 和 DeepSeek，证据段落会发给 DeepSeek。不要输入敏感信息。没有 key 时仍可浏览资料和跑离线测试。
- 当前语料规模适合内存检索，尚未接入生产权限系统和文档增量同步。
- 成本是按 `.env` 中的单价估算，平台调价后需要更新配置。
