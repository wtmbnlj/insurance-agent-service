# 保险产品智能顾问 Agent 系统

基于 **LangGraph 多工作流 + 父子块 RAG** 的保险商城智能客服：意图识别后分流到产品咨询 / 理赔 / 转人工 / 寒暄 / 兜底，条款回答可逐级溯源到章节，前端逐字流式输出。

## 功能

- **意图路由**：5 类意图（`recommendation_plan` 产品咨询、`claim` 理赔、`human_handoff` 转人工、`chitchat` 寒暄、`fallback` 兜底），用 `Command(goto=...)` 跳转对应工作流
- **知识库**：MinerU 版面还原解析保险条款 PDF → LLM 按章节清洗成 Markdown → 「父块（章节）+ 子块（段落）」两级切分
- **溯源**：子块带 `section_path`，命中子块后回表取父块拼上下文，回答能定位到「第 8 章 · 8.1 重度疾病」
- **检索**：Milvus 混合召回 20 条 → 客户端调 DashScope `gte-rerank-v2` 精排取 TopN；重排异常降级保留原序
- **工具**：`@tool` 产品查询 / 条款检索 / 方案保存，走 ReAct
- **记忆**：`AsyncPostgresSaver` 按 `thread_id` 持久化多轮对话
- **流式**：`astream_events` v3 按 namespace 去重推送 token，前端打字机效果
- **前端**：React 18 + Ant Design + Vite

## 技术栈

Python · LangGraph · FastAPI · SSE · SQLAlchemy(async) + asyncpg · PostgreSQL · Milvus · MinerU · Ollama(qwen3-embedding) · DashScope GTE-Rerank · DeepSeek · Docker Compose

## 快速开始

```bash
cd agent-service
uv sync
cp .env.example .env       # 填 DB_* / DEEPSEEK_API_KEY / MINERU_TOKEN / DASHSCOPE_API_KEY
uv run python -m app.main  # Windows 下必须用 python -m 方式（uvicorn 会撞 psycopg3 Proactor）

# 依赖服务（PostgreSQL / Milvus / etcd / MinIO）
cd ../deploy && docker compose up -d

# 灌知识库
uv run python scripts/ingest_rag.py

# 前端
cd ../frontend && npm i && npm run dev
```

## 目录结构

```
agent-service/
  app/
    main.py             FastAPI 入口 + lifespan（DB / checkpointer）
    agents/             orchestrator / intent_router / insurance_advisor / chitchat / tools / schemas
    rag/                pipeline（解析+切分）/ retriever（检索+重排）/ repository / models
    modules/            chat / chat_thread / product / insurance_plan
    core/               config / logging / exceptions
    infra/              database / checkpointer
  scripts/ingest_rag.py 五步灌库
deploy/                 docker-compose.yml、Milvus 配置
frontend/               React 前端
postgres/               初始化 SQL
```

## 关键设计

- **max_tokens 截断**：条款清洗时 `max_tokens=10000` 会把整篇 Markdown 截断，而切分发生在清洗之后 —— 第 8 章疾病定义只剩 1,688 字。提到 64000 后恢复 38,407 字。
- **重排放客户端**：Milvus 3.x 的 rerank 不支持 `ali` provider，改成 Python 侧调 DashScope，失败时降级保留原序，不阻塞主流程。
- **父子块回表**：子块用于精确匹配，父块提供上下文，避免把整个章节塞进向量库导致召回偏移。

<!-- 界面截图：把截图放到 docs/screenshots/ 后，取消下面注释并改文件名
## 界面截图

![界面截图](docs/screenshots/home.png)
-->
