# PaperTrans

PaperTrans 是面向科研阅读的 PDF 论文翻译平台。用户在 Vue 工作台上传论文，选择自己配置的 OpenAI 兼容模型，再由 FastAPI、Celery 和 PDFMathTranslate 完成异步翻译。项目重点实现账号隔离、模型配置、任务恢复、结果复用和可追踪的交付流程。PDF 的排版与公式处理依赖上游 PDFMathTranslate 1.9.11。

## 功能

- **论文工作台**：注册登录、拖拽上传 PDF、选择源语言和目标语言、查看任务阶段、取消与重试、搜索历史任务和下载译文。
- **自定义模型**：用户输入 Base URL 与 API Key，后端调用兼容接口的 `/models` 获取列表。可搜索选择或手动填写模型 ID，支持连接测试和刷新。密钥加密存入数据库，页面只显示脱敏状态。
- **异步与恢复**：MySQL 保存任务状态和待投递记录，Redis 承载队列、锁与限流。Celery Worker 执行翻译，Beat 扫描未投递或租约过期的任务。
- **结果复用**：按文件哈希及翻译选项查找已有任务。重复提交可复用有效结果，避免重复调用模型。
- **实时状态**：前端使用带认证头的 SSE 读取任务状态，提供阶段信息、断线重连与下载入口。

## 技术架构

| 层次 | 技术 | 职责 |
| --- | --- | --- |
| 前端 | Vue 3、TypeScript、Vite、Nginx | 工作台、静态资源、API 与 SSE 代理 |
| API | Python 3.12、FastAPI、Pydantic、JWT | 认证、文件与任务接口、模型配置 |
| 持久化 | MySQL 8.4、SQLAlchemy 2、Alembic | 用户、文件、配置、任务与执行租约 |
| 队列 | Redis 7.4、Celery | 消息投递、Worker 执行、定期恢复 |
| 翻译 | PDFMathTranslate / PDF2ZH 1.9.11、HTTPX | PDF 排版处理与模型请求 |
| 验证 | Pytest、Playwright、Ruff、Prettier | 后端、浏览器与格式检查 |

```mermaid
flowchart LR
    Browser[浏览器] --> Web[Nginx / Vue 工作台]
    Web -->|/api 与 /health| API[FastAPI]
    API --> DB[(MySQL)]
    API --> Redis[(Redis)]
    API --> Files[(共享文件卷)]
    Redis --> Worker[Celery Worker]
    Beat[Celery Beat] --> DB
    Beat --> Redis
    Worker --> DB
    Worker --> Files
    Worker --> PDF[隔离的 PDF2ZH 子进程]
    PDF --> Model[用户配置的模型 API]
```

任务提交先检查用户归属、文件哈希和结果缓存，再写入 MySQL。消息发布失败时，Beat 根据数据库状态补投。Worker 领取任务时获取租约和执行令牌，完成后仅允许当前令牌提交结果，避免旧执行者覆盖新结果。

```mermaid
sequenceDiagram
    participant U as 用户
    participant A as FastAPI
    participant D as MySQL
    participant Q as Redis
    participant W as Worker
    participant M as 模型 API
    U->>A: 上传 PDF、提交翻译配置
    A->>D: 校验归属、查找已有结果、写入 PENDING
    A->>Q: 投递任务
    A-->>U: 返回任务 ID
    Q->>W: 消费任务
    W->>D: 领取租约及执行令牌
    W->>M: 通过 PDF2ZH 处理并请求模型
    M-->>W: 返回译文
    W->>D: 校验令牌并提交结果状态
    U->>A: SSE 查询状态、下载 PDF
    A-->>U: 阶段状态与译文文件
```

## 工程实践

- 用户行锁、唯一约束与提交锁共同处理并发提交。任务代次、租约和执行令牌处理重复投递、取消及过期 Worker 回写。
- 翻译在隔离子进程执行。模型密钥不进入命令行，异常响应只使用安全错误码；用户凭据和排队任务中的凭据快照均加密保存。
- 模型列表由后端请求，URL 规范化兼容已有 `/v1` 路径；修改 URL 或密钥会清空旧列表。模型接口拒绝重定向，并校验目标网络地址。
- 单篇 PDF 的段落请求复用 HTTP 连接，识别输出截断、空结果、拒绝生成与常见服务错误。临时失败由任务层控制重试次数。

## 目录

```text
PaperTrans/
├── frontend/              Vue 源码、Nginx 配置与独立 Dockerfile
├── backend/
│   ├── app/               FastAPI、认证、服务、翻译适配器、Celery
│   ├── migrations/        Alembic 数据库迁移
│   ├── scripts/           密钥初始化、测试与维护脚本
│   ├── benchmarks/        测评记录
│   ├── pyproject.toml     Python 依赖和工具配置
│   └── uv.lock            Python 依赖锁文件
├── docs/                  架构、模型配置与测评说明
├── docker-compose.yml     完整部署
└── .env.example           环境变量模板
```

## 快速启动

需要 Docker Desktop 或 Docker Engine 与 Compose。首次在仓库根目录执行：

```powershell
Copy-Item .env.example .env
uv run --project backend python backend/scripts/init_credentials.py
docker compose up -d --build --wait
```

Linux/macOS 将第一行改为 `cp .env.example .env`。`init_credentials.py` 会将加密主密钥写入 Git 忽略的 `.env`，再次运行会保留已有值。启动后打开 [工作台](http://localhost:8000)，注册账号，在“模型配置”中填写自己的 Base URL 和 API Key，获取模型列表或手动输入模型 ID，再上传 PDF 翻译。接口文档在 [localhost:8002/docs](http://localhost:8002/docs)。模型请求可能产生服务商费用。

Compose 默认只在本机映射端口。工作台 `WEB_PORT=8000`、API `API_PORT=8002`、MySQL `MYSQL_PORT=23306`、Redis `REDIS_PORT=26379`，占用时可在 `.env` 中调整。关闭服务执行 `docker compose down`，保留数据卷。重新部署时需保留原 `.env` 中的 `CREDENTIAL_ENCRYPTION_KEY`，否则已有模型配置及排队任务无法解密。

### 配置

| 变量 | 用途 |
| --- | --- |
| `WEB_PORT`、`API_PORT` | 本机前端与 API 端口 |
| `MYSQL_PASSWORD`、`MYSQL_ROOT_PASSWORD` | 新建 MySQL 数据卷时的数据库密码 |
| `JWT_SECRET` | 登录令牌签名密钥 |
| `CREDENTIAL_ENCRYPTION_KEY` | 用户模型密钥的持久化加密主密钥，由初始化脚本生成 |
| `MODEL_REQUEST_TIMEOUT` | 模型列表接口超时，默认 15 秒 |
| `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`DEFAULT_MODEL` | 可选的服务默认模型；用户自建配置在页面填写 |
| `MAX_UPLOAD_BYTES`、`MAX_PAGES`、`TASK_TIMEOUT` | 上传、页数与任务耗时限制 |

`.env.example` 包含其余可选项。对外部署前应更换模板中的数据库密码和 `JWT_SECRET`，配置 HTTPS 反向代理及访问控制。修改已有数据卷的 MySQL 密码需要同步修改数据库用户密码，单改 `.env` 不会更新现有用户。管理员可用 `MODEL_ENDPOINT_ALLOWED_CIDRS` 精确放行本地模型网段，具体见[模型配置说明](docs/MODEL_CONFIG.md)。

### 独立开发

后端需要 Python 3.12、[uv](https://docs.astral.sh/uv/)；前端需要 Node.js 22.12+ 和 npm。先在仓库根目录启动基础设施：

```powershell
docker compose up -d mysql redis
cd backend
uv sync --frozen --extra engine
uv run python scripts/init_credentials.py
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8002
```

在另一个 `backend` 终端启动 Worker：

```powershell
uv run celery -A app.workers.celery_app:celery_app worker -P solo --loglevel=WARNING
```

再开一个终端启动恢复扫描：

```powershell
cd backend
uv run celery -A app.workers.celery_app:celery_app beat --loglevel=WARNING
```

前端在独立终端运行：

```powershell
cd frontend
npm ci
npm run dev
```

开发页面为 [localhost:5173](http://localhost:5173)，Vite 将 `/api` 和 `/health` 代理到 `127.0.0.1:8002`。改用其他 API 地址时设置 `API_PROXY_TARGET`。Windows 开发使用 Celery solo，容器部署使用 Linux Worker。更多说明见[前端](frontend/README.md)与[后端](backend/README.md)。

## 测评记录

仓库保留了已完成的测评记录，测试代码、测试辅助脚本和测试夹具保存在本地工作区，不随开源版本发布。公开的结果可用于了解当时的环境和观察值，无法直接作为当前版本的自动化回归证明。

历史 HTTP 突发测评记录 760 次提交，100 并发新任务场景达到 44.01 QPS。该场景使用文件复制型测试翻译器，测量 API、数据库与队列，不代表真实模型翻译吞吐。执行环境、样本和原始数据见[基准报告](docs/BENCHMARK.md)。单次真实模型一页 PDF 翻译的验收记录见[模型配置说明](docs/MODEL_CONFIG.md)。

发布前可在本地运行 `cd backend` 后执行 `uv run ruff check .` 和 `uv run ruff format --check .`，前端在 `frontend` 运行 `npm run build`、`npm run format:check`。

## 已知边界与来源

系统当前输出单语译文 PDF。扫描件和复杂版面的效果取决于上游 PDF2ZH，需要人工检查。用户文件与结果没有自动过期策略，长期运行需管理存储空间。JWT 目前只有 Access Token；外部模型调用在 Worker 故障后可能重复发生。

排版翻译使用 [PDFMathTranslate / PDF2ZH 1.9.11](https://github.com/PDFMathTranslate/PDFMathTranslate/tree/v1.9.11)。项目许可证见[LICENSE](LICENSE)，分发与部署时应同时遵守上游及其他依赖的许可要求。实现和设计细节见[架构文档](docs/ARCHITECTURE.md)。
