# 开发状态

项目目录：`D:\code\PaperTrans`。更新日期：2026-12-03（Asia/Shanghai）。

## 前后端分离（当前）

后端整体迁入 backend，Vue 保持 frontend 独立项目。后端移除静态页面挂载，两个镜像分别构建；新增 Nginx 前端服务代理 API、上传下载及 SSE。现有工作台入口仍为 localhost:8000，后端文档改为 localhost:8002/docs。各项目独立开发命令和部署方式已更新到 README 与 docs/FRONTEND.md。

分离后 Python 34 项通过、浏览器 7 项通过，浏览器使用独立 Vite 与 API 验证上传、SSE、下载和配置。Nginx 实际部署的页面资源、缓存、健康检查、注册登录、认证代理和后端 API 边界检查通过；加密主密钥原值保留。原始记录为 backend/benchmarks/results/separation-python.xml 和 separation-deployment.json。

## 动态模型配置交付（当前）

已将原预设供应商配置升级为任意 OpenAI 兼容接口：用户填写 URL 和密钥，后端真实获取模型，可搜索选择或手动输入，支持测试连接、刷新和凭据变更清空。密钥独立加密保存，任务保存加密快照；旧配置需补填凭据。详细使用、迁移和安全说明见 docs/MODEL_CONFIG.md。以下历史记录描述此前阶段，不代表当前凭据设计。

本轮真实 DeepSeek API 返回两个模型，真实一页 PDF 翻译成功（49.625 秒、1 次执行），实际无效密钥/错误路径/非法 URL/超时验证通过。Python 34 项、真实浏览器 1 项、常规浏览器 7 项通过，原始证据在 backend/benchmarks/results/dynamic-models-live 和 dynamic-models-python.xml。常规浏览器的 FakeTranslator 与本轮真实翻译分开记录。

## 多供应商配置与留白修复

已按用户要求先说明修改方案再实施。新增按账号持久化的模型配置管理，支持 DeepSeek、Kimi 与自定义 OpenAI 兼容服务的配置名称、模型列表和默认模型，以及工作台两级选择。凭据仍由环境变量管理，前端和配置表不保存密钥；未配置服务可保存方案但不能提交翻译。任务记录提交时的供应商、接口、模型和配置名快照，编辑/删除方案不改变队列中的任务。默认配置的旧缓存摘要兼容已通过专门回归验证。

右侧大块白区确认主要来自先前检查遗留的 1440px 设备模拟，已清除该模拟。页面内容宽度上限同时改为自适应。Playwright 验证 1920px 主区域右边缘贴合视口、无横向溢出，390px 手机配置表单可以保存。实际部署浏览器检查也确认主区域右边缘与视口对齐，无控制台错误或警告；检查结束不保留模拟视口。

验证结果：Python 33 项回归通过（9 项外部服务/真实引擎检查未选入本轮），Chromium 7 项端到端通过，vue-tsc、Vite、Prettier、Ruff 及 52 个 Python 文件格式检查通过。迁移 f21b8ac39de0 已在测试库和实际库执行，重复升级及 Alembic check 通过。Docker 已部署并全部健康，Worker 中服务默认和 DeepSeek 可用，Kimi 和兼容服务因未配置显示不可用；没有调用付费模型。说明见 docs/MODEL_CONFIG.md。

## Vue 3 前端交付

根据新增需求，已实现 Vue 3 + TypeScript + Vite 前端：翻译工作台、统计、登录注册、PDF 拖拽上传、语言和模型设置、任务详情、SSE 阶段状态、取消重试、授权下载、文件名搜索、状态筛选和分页。提供桌面及 390px 手机布局，使用 sessionStorage 保存当前标签页认证，退出或认证失效时清理个人状态与实时连接。

后端新增只读公开配置接口，任务响应增加文件名/大小，列表增加在用户权限范围内的服务端搜索筛选。Docker 新增 Node 构建阶段，静态资源由 FastAPI 同源提供。工作台已部署至 http://localhost:8000，原 /docs 接口文档仍保留；现有 DeepSeek 配置保持有效，未发起真实模型翻译。

前端交付验证：vue-tsc 和 Vite 生产构建通过，Prettier 检查通过，Python 离线回归 27 项通过，Ruff 检查及 48 个 Python 文件格式检查通过。Chromium 5 项端到端测试全部通过（最终耗时 20.2 秒），通过真实 MySQL、Redis、Celery 与明确标记的 FakeTranslator 验证；原始报告为 backend/benchmarks/results/frontend-playwright.json。已在实际部署页面检查桌面布局与控制台，无浏览器错误或警告。前端源码与复现说明见 docs/FRONTEND.md。

## 已实现

已完成 FastAPI 接口、PDF 校验/哈希/安全存储、JWT/Argon2、MySQL 实体与迁移、Redis Lua 锁及滑动限流、Celery 队列、持久化补投、租约与执行令牌隔离、有限重试/取消/超时、SSE、下载和个人统计。真实翻译适配固定版本 PDF2ZH，独立 FakeTranslator 仅用于测试。已建立非 root Docker 部署、独立测试 Compose、源代码学习与面试文档。

## 验证进度

最终基础全量测试为 32 项通过、1 项真实模型测试跳过；新增 HTTP 限流检查单独通过 1 项，共 33 个不同测试已通过。服务测试使用真实 MySQL 8.4、Redis 7.4 和独立 Celery Worker。证据为 backend/benchmarks/results/services.xml、rate_test.xml 和 rate_limit.json。

10/30/50/100 并发的最终 HTTP 提交全部返回 202，缓存/未命中各 380 个样本。381 个测试翻译任务全部 SUCCESS，380 次重复请求复用同一已有任务。100 并发缓存提交 62.34 QPS，新任务提交 44.01 QPS；数据库端到端平均 19.353 秒，包含测试队列积压。诊断轮次保留在 backend/benchmarks/results/initial、intermediate、third，完整数据在 final/，不删除失败轮次。

Docker 镜像实际构建成功，MySQL/Redis/API/Worker/Beat 健康检查通过，Alembic 重复升级成功且 check 无新增迁移。容器中已验证 PDF2ZH 1.9.11 可导入；显式离线 Compose 验证上传→Celery 消费→成功→SSE→下载及缓存命中，记录见 docker_smoke.json。验证后恢复默认真实 PDF2ZH 配置。

uv sync --frozen --extra engine、Ruff 检查及格式检查均已执行。Swagger /docs、/openapi.json 和 /health 可访问。已进行阶段性本地 Git 提交，未推送远程仓库。

最终默认离线测试：25 passed、9 skipped（8 项真实服务检查需显式启用，1 项真实模型检查需授权），耗时 7.47 秒。真实服务全量与新增限流检查的结果分别记录，不将这些跳过项误计为通过。Ruff 最终检查通过，45 个 Python 文件格式一致。部署恢复后 health.translator=pdf2zh，五个常驻容器均 healthy，证据在 deployment.json。

## 修复的实测问题

- PDF2ZH 导入新版腾讯 SDK 失败：固定兼容 SDK 3.0.1353。
- MySQL FLOAT 不适于秒级 epoch 租约：改为 DOUBLE 并提供迁移。
- 将发布间隔误作业务可执行时间：拆分 next_dispatch 与 dispatched_at。
- 高并发连接池/线程池相互等待：认证短 Session、FastAPI 函数级依赖清理。
- 缓存热提交无意义锁竞争：增加命中和已有任务快路径。
- 配额锁扫描与 Worker 写入竞争：READ COMMITTED + 用户行锁 + 非锁定计数。
- Windows 禁止绑定本机默认数据库端口：宿主机使用可配置的 23306/26379，容器内部仍为 3306/6379。

## 外部阻塞及边界

已确认系统环境变量 DEEPSEEK_API_KEY 可用，本地被 Git 忽略的 .env 通过变量引用将其映射到 OPENAI_API_KEY，接口为 https://api.deepseek.com，默认模型为 deepseek-flash。密钥未写入源码或日志。此前“未提供密钥”的阻塞已解除；仍未获得付费调用授权，未执行真实模型端到端测试，不将文件复制结果称作真实翻译。首次真实运行还需要布局模型/字体下载可达。当前是单机共享卷设计，无完整历史尝试表、JWT 撤销、自动存储保留策略或跨机器存储。
