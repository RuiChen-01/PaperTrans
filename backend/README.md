# PaperTrans 后端

独立 Python 3.12 / FastAPI 项目，提供 API、Celery Worker 和迁移，不构建或托管前端。

## 本地启动

在仓库根目录执行 `docker compose up -d mysql redis`，然后在 backend 目录执行：

```powershell
uv sync --frozen --extra engine
# 仓库内默认读取根目录 .env；需要独立配置时复制 .env.example 为 backend/.env。
uv run python scripts/init_credentials.py
uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 8002 --no-access-log
```

另一终端进入 backend，执行 `uv run celery -A app.workers.celery_app:celery_app worker -P solo --loglevel=WARNING`，需要恢复扫描时再运行 `uv run celery -A app.workers.celery_app:celery_app beat --loglevel=WARNING`。Windows 开发使用 solo，Docker 使用 Linux Worker。

接口文档 http://localhost:8002/docs，健康检查 /health。前端开发另在 frontend 启动，默认代理到 8002，不需要前端导入 Python 代码或放宽 CORS。

## 配置

系统环境变量优先，其次 backend/.env，最后仓库根目录 .env。后端单独复制到其他目录后仅需自身 .env。用户模型密钥由页面输入后提交后端，加密主密钥必须持久保留，详见仓库 docs/MODEL_CONFIG.md。

## 检查

在 backend 目录运行 `uv run ruff check .` 和 `uv run ruff format --check .`。测试代码与测试辅助脚本仅保留在开发工作区，不随公开仓库发布。
