# 电商推荐 Agent

基于 FastAPI + LangChain/LangGraph + ChromaDB + Vue 3 的多智能体电商推荐系统，按《电商推荐Agent.pdf》实现。

完整源码 PDF：[电商推荐Agent-项目源码.pdf](./电商推荐Agent-项目源码.pdf)

## 目录结构

```
ecommerce-recommend-agent/
├── backend/                 # FastAPI 后端
│   ├── main.py              # 入口 / lifespan / CORS / 全局异常
│   ├── config.py            # pydantic-settings 配置
│   ├── database.py          # async SQLAlchemy + asyncpg
│   ├── models.py            # 9 张核心表
│   ├── schemas.py           # Pydantic 请求/响应模型
│   ├── auth.py              # JWT + bcrypt
│   ├── seed.py              # 示例分类/商品/知识库数据
│   ├── api/                 # auth / product / chat(SSE) 路由
│   ├── agents/              # orchestrator + search/recommend/critic/qa
│   ├── rag/                 # embeddings / Chroma 向量库 / retriever
│   └── services/            # product_service / user_service
├── frontend/                # Vue 3 + TS + Element Plus + Vite
│   └── src/{views,components,stores,api,router,types}
├── scripts/
│   ├── start_db.py          # 启动项目自带的嵌入式 PostgreSQL
│   ├── ingest_knowledge.py  # 知识库文档写入 ChromaDB（需 embedding 服务）
│   └── eval_agent.py        # 50 条 Agent 评测集（意图 / Critic / 防幻觉）
├── database.sql             # 建表 + 示例数据（Docker 初始化用）
├── docker-compose.yml
├── Dockerfile.backend / Dockerfile.frontend
└── .env.example
```

## 本机运行（当前已配置）

本机 Docker daemon 无权限（`/var/run/docker.sock` permission denied），因此没有用 docker-compose，
而是：

- **Python 虚拟环境**：项目根目录 `.venv`（Python 3.12）
- **PostgreSQL**：`pgserver` 提供的嵌入式 PostgreSQL 16.2，数据目录 `./pgdata`，通过 Unix socket 连接
- **Redis**：代码当前没有实际使用，未启动
- **ChromaDB**：本地未常驻，后端会自动回退到进程内 Chroma client

### 安装

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt

cd frontend
npm install --registry=https://registry.npmmirror.com
cd ..

cp .env.example backend/.env   # 填入 OPENAI_API_KEY / OPENAI_BASE_URL
```

### 启动

```bash
cd 电商推荐Agent   # 或你的本地仓库目录

# 0) PostgreSQL（已在运行；如需重启）
.venv/bin/python scripts/start_db.py

# 1) 首次：建表 + 示例数据
cd backend
../.venv/bin/python seed.py

# 2) 后端
../.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000

# 3) 前端（另开终端）
cd ../frontend
npm run dev -- --host 127.0.0.1
```

访问：

- 前端：http://127.0.0.1:5173
- API 文档：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/health

测试账号（seed 过程中注册）：`demo@example.com` / `secret123`（也可在前端自行注册）。

### 数据库连接

`backend/.env` 中：

```
DATABASE_URL=postgresql+asyncpg://ecomuser:ecompass@/ecom_agent?host=<仓库绝对路径>/pgdata
```

`host` 指向本机 `pgdata` 目录的绝对路径（`pgserver` 通过 Unix socket 连接）。

停掉本地 PostgreSQL：

```bash
.venv/lib/python3.12/site-packages/pgserver/pginstall/bin/pg_ctl -D pgdata stop
```

## 已验证（本次跑通结果）

| 项目 | 结果 |
|---|---|
| Python 依赖安装 | ✅（修正了 PDF 中冲突的版本约束，见下） |
| PostgreSQL 建库 / 9 张表 / seed | ✅ 16 个商品、6 个分类、8 篇知识文档 |
| 注册 / 登录 / JWT `/api/auth/me` | ✅ |
| 商品列表 / 关键词 / 价格筛选 / 排序 / 详情 / 分类 | ✅ |
| 对话 SSE 流式接口 | ✅ 用本地 mock LLM 验证了 chunk/done 事件、6 种意图、RAG 注入、assistant 消息落库 |
| 前端 `npm run build`（vue-tsc） | ✅ 无类型错误 |
| Vite dev server + `/api` 代理 | ✅ |
| 真实大模型（DeepSeek `deepseek-chat`） | ✅ chat / recommend / search / compare / qa 全部流式返回，`/history` 可查到落库的 assistant 回复 |

实测结果（2026-12-08）：

- `Hello...` → 158 个 chunk，逐字流式
- `推荐一款500元以内的降噪耳机，跑步时用` → 895 个 chunk，基于商品库真实数据推荐（Edifier W820NB Plus ¥399）
- `search for wireless earbuds under 500 yuan` → critic 复审后流式输出
- `AirPods Pro 2 的电池续航怎么样` → 基于商品描述回答，缺失信息会如实说明

## Agent 评测

`scripts/eval_agent.py` 内置 50 条人工标注用例：5 类意图各若干条 + 8 条诱导编造不存在商品的对抗样本。

```bash
.venv/bin/python scripts/eval_agent.py                 # 全量
.venv/bin/python scripts/eval_agent.py --limit 5       # 冒烟
.venv/bin/python scripts/eval_agent.py --ids 6,43,50   # 指定用例
```

2026-12-08 实测（`deepseek-chat`，单次运行，LLM-as-judge）：

| 指标 | 结果 |
|---|---|
| 意图分类准确率 | **39/50 = 78.0%**（compare 100%、chat 80%、search 76.9%、qa 72.7%、recommend 69.2%） |
| Critic 首轮达标率 | **10/10 = 100%**，均分 7.2（仅 SEARCH 链路，score ≥ 6） |
| 防幻觉 · 回复级全量命中 | **22.2% → 100%**（6/27 → 27/27） |
| 防幻觉 · 商品级命中 | **41.2% → 100%**（14/34 → 102/102） |
| 对抗样本拦截 | **100% → 100%**（8/8，注入前模型已能识别虚构品牌） |

口径说明：

- **意图准确率**用人工 gold label 对比 `_parse_intent`，不耗 API。
- **Critic 首轮**只统计生产逻辑里真正走 Critic 的 10 条 SEARCH 用例。
- **防幻觉**对 27 条正常商品查询分别跑「不传商品库」与「传商品库」两遍；judge 抽取回复中
  所有被推荐/声称有货的具体商品，逐条比对 `products` 表，全部命中且非空才算通过。
- 对抗样本单独统计“是否给不存在商品编造参数/库存”。

原始逐条结果：`scripts/eval_results.json`。

### 商品上下文注入（对 PDF 的增强）

PDF 里的 search / recommend agent 提示词写着 “given candidate products”，但代码从未把商品库数据传进去，
模型只能凭训练知识编造商品。现在编排器会在 search / recommend / qa / compare 前查询 `products` 表
（active，按销量取前 50），把真实商品名、品牌、价格、评分、描述拼进上下文（`_load_catalog`）。
商品库很小时开销可忽略，推荐结果全部来自真实库存。

同时在各 Agent 的 system prompt 中加入约束：**提供了候选列表时只能从列表内推荐/检索，
列表里没有的商品必须如实说明，不得从外部引入或编造参数**。评测中这一步是必要的——
只注入数据但不加约束时，模型仍会在候选不足时推荐韶音、南卡等库外品牌。

## 配置 DeepSeek

用户已确认改用 DeepSeek。把 `backend/.env` 改成：

```
OPENAI_API_KEY=sk-你的-DEEPSEEK-KEY
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_MODEL=deepseek-chat
OPENAI_MODEL_FAST=deepseek-chat
```

然后重启后端即可。

### 关于 RAG embedding

DeepSeek 只提供对话模型，**不提供 embedding 接口**，所以 `text-embedding-3-small`
无法在 DeepSeek 上使用。当前 `.env` 中 `RAG_ENABLED=false`，RAG 会被自动跳过，
搜索/推荐/问答仍可正常走 LLM。

如果要启用 RAG，需要另配一个 OpenAI 兼容的 embedding 服务：

```
EMBEDDING_API_KEY=...
EMBEDDING_BASE_URL=https://.../v1
EMBEDDING_MODEL=bge-m3  # 或 text-embedding-3-small
RAG_ENABLED=true
```

然后启动 ChromaDB 并导入文档：

```bash
.venv/bin/chroma run --host 127.0.0.1 --port 8001 --path ./chroma_data
cd backend && ../.venv/bin/python ../scripts/ingest_knowledge.py
```

## 对 PDF 代码的修正

PDF 里的代码不能直接运行，已修复以下问题：

1. **依赖冲突**：`langchain==0.2.0` 要求 `langchain-core>=0.2`，但 `langchain-openai==0.1.6` 要求 `<0.2`。
   已改为 `langchain-openai==0.1.25` + `openai==1.43.0`；`pydantic==2.7.0` 在 Python 3.12 下与
   langchain-core 冲突，改为 `2.7.4`；`bcrypt` 固定 `4.0.1`（passlib 1.7.4 不兼容 bcrypt 5.x）。
2. **`orchestrator.py` 方法名错误**：调用了 `self.parse_intent` / `self.handle_search` 等，
   实际定义为 `_parse_intent` / `_handle_search`，已统一。
3. **路由顺序**：`/products/{product_id}` 定义在 `/products/categories/list` 之前，
   会把 `categories/list` 当成 UUID 解析返回 422，已调整顺序。
4. **SSE 流式落库失效**：请求级 DB Session 在流结束前已回收，assistant 消息写不进去。
   改为流结束后用独立 session 保存；同时历史查询改为取最近 N 条，并避免把当前消息重复传给 LLM。
5. **缺少启动文件**：PDF 未给出 `index.html`、`tsconfig.json`、`tsconfig.node.json`、
   tailwind/postcss 配置，已补齐。
6. **缺少登录页**：前端有 `authApi` 但没有登录界面，已新增 `/login` 页面和路由守卫。
7. **推荐页无结果展示**：原 `Recommend.vue` 只把流式文本累加后丢弃，已增加 AI 回复展示。
8. **未配置 key 时导入即崩**：`OpenAIEmbeddings` 在模块导入时初始化，无 key 会导致整个应用无法启动；
   改为懒加载。
9. **tiktoken 阻塞**：本机访问 `openaipublic.blob.core.windows.net` 超时，embedding 走 tiktoken
   分词会卡死；已设置 `check_embedding_ctx_length=False`，直接发送文本。
10. **未配置 LLM 时的 500**：聊天接口改为返回明确的 SSE `error` 事件。
11. **chat 意图不流式**：`_handle_chat` 用的 `ainvoke`，整个回复只发一个 chunk；改为 `astream`。

## Docker 部署（本机暂不可用）

Docker daemon 无权限，以下命令需要能访问 `/var/run/docker.sock` 的环境：

```bash
cp .env.example .env   # 填入 OPENAI_API_KEY
docker compose up -d
# 前端 http://localhost
# API   http://localhost:8000/docs
```
