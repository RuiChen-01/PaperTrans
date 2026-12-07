# PaperTrans 前端

独立 Vue 3 + TypeScript + Vite 项目，使用 Node.js 22.12+。

```powershell
npm ci
npm run dev
```

打开 http://localhost:5173。开发服务器通过 Vite 将 /api 和 /health 代理到 http://127.0.0.1:8002，可通过进程环境变量 API_PROXY_TARGET 更换目标。浏览器仅请求相对路径，不保存模型密钥，不需要 Python 依赖。

`npm run build` 仅构建前端；`npm run preview` 也代理 API，可用 API_PROXY_TARGET 指定地址。

Dockerfile 单独构建 Vue，再由 Nginx 提供 dist。生产 /api 和 /health 代理到 Compose 的 api:8000，上传上限 32 MiB，SSE 禁用缓存及缓冲并使用长连接超时。入口由根目录 WEB_PORT 配置（默认 8000）。修改 nginx.conf 后重新构建前端镜像即可。

## 构建检查

运行 `npm run build` 和 `npm run format:check`。浏览器测试文件仅保留在开发工作区，不随公开仓库发布。
