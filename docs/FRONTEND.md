# 前后端分离

## 独立项目

frontend 是独立 Vue 3 + TypeScript + Vite 项目，有自己的 package.json、锁文件、构建、测试和 Dockerfile。backend 是独立 Python + uv 项目，有自己的依赖锁、app、迁移、测试、脚本和 Dockerfile。根目录只负责部署编排、共享说明和环境模板。

FastAPI 仅提供 API、/health 和 /docs；已删除 StaticFiles 挂载，不再依赖 frontend/dist。后端镜像不安装 Node、不复制前端文件；前端镜像不包含 Python、业务密钥或后端源码。

## 请求与端口

```mermaid
flowchart LR
    Browser[浏览器 localhost:8000] --> Web[Nginx 前端服务]
    Web --> Static[Vue 静态资源]
    Web -->|/api 和 /health| API[FastAPI api:8000]
    Dev[Vite localhost:5173] -->|开发代理| LocalAPI[FastAPI localhost:8002]
    API --> Worker[Redis 与 Celery]
    API --> DB[(MySQL)]
```

生产入口维持 localhost:8000，API 直接访问端口改为 8002。可在根目录 .env 用 WEB_PORT、API_PORT 调整。Nginx 通过 Docker DNS 动态解析 API 容器，后端重建无需重新构建前端。

/api 代理保留完整 URI、认证头和上传下载响应，关闭 SSE 缓冲、缓存并延长读取超时。32 MiB 上传限制覆盖后端默认 30 MiB PDF 限制；若管理员增大后端上限，应同步调整 frontend/nginx.conf 的 client_max_body_size。HTML 不缓存，带内容哈希的 /assets 允许长期缓存；缺失资源返回 404。

前端仅使用相对 API 路径，开发和构建预览由 Vite 代理，默认目标 http://127.0.0.1:8002，API_PROXY_TARGET 可覆盖。无需把凭据写入 VITE 环境变量，也无需开放跨域认证。

## 开发与构建

后端进入 backend，执行 uv sync --frozen --extra engine、uv run alembic upgrade head，再运行 uv run uvicorn app.main:app --port 8002。数据库和 Redis 可由根目录 docker compose up -d mysql redis 启动。

前端进入 frontend，执行 npm ci、npm run dev；打开 localhost:5173。生产构建 npm run build，预览 npm run preview。完整容器启动在根目录执行 docker compose up -d --build --wait。单独重建用 docker compose build frontend 或 docker compose build api。

详细命令见 [前端 README](../frontend/README.md)、[后端 README](../backend/README.md)。

## 凭据与内部验证

历史验证在开发工作区使用独立 Vite 18090、API 18086、Celery Worker、专用 MySQL 和 Redis 13 号库完成。测试目录、测试辅助脚本和夹具未随开源代码发布，公开仓库提供测评记录与运行代码。

真实模型浏览器测试的历史记录位于 backend/benchmarks/results/dynamic-models-live。真实用例关闭 trace、截图、录像，密钥保存后从表单清除；前端不持久化模型密钥、不读取后端已保存明文。动态模型和实际翻译证据见 [模型配置](MODEL_CONFIG.md)。

JWT 只存当前标签页 sessionStorage 并通过 Authorization 传递。退出或切换账号时中止 SSE、清理状态；断线退避重连，阶段来自持久化状态，不估算百分比。
