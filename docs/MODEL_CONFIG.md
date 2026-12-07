# 动态模型配置

## 页面使用

1. 登录工作台，打开“模型配置”，新建配置并填写名称、Base URL 和 API Key。没有服务商目录或预设模型限制。
2. 点击“刷新模型列表”，由后端调用实际 `/models` 接口；在可搜索的下拉框选择默认模型。支持直接输入模型 ID，兼容不提供模型列表接口的服务。
3. “测试连接”验证真实模型列表接口的连通性和认证，不发起文本生成。不支持 `/models` 时仍可保存手动模型，实际生成权限需通过翻译验证。
4. 保存后返回工作台选择配置及模型，上传 PDF，开始翻译。

修改 Base URL 或 API Key 会立即清空旧模型列表、默认模型和验证状态，中止旧请求，重新获取后再选择。编辑已保存配置时，密钥留空表示复用；修改地址后必须重新输入密钥。保存响应仅返回固定脱敏标记，不回传密钥。每个账号最多保存 20 套配置。

接口地址会去掉尾部斜杠及误填的 `/models`、`/chat/completions`。保留现有 `/v1` 和自定义路径，先请求 `Base URL/models`；仅在返回 404 且末尾没有版本路径时尝试 `/v1/models`，成功后将规范地址回填。不会自动跟随重定向转发密钥。

## 部署与凭据

首次部署，在项目根目录运行：

```powershell
uv run --project backend python backend/scripts/init_credentials.py
docker compose up -d --build --wait
```

初始化脚本将独立 Fernet 主密钥写入 Git 忽略的 `.env`，已有密钥保持不变。API、Worker 和数据库备份恢复必须使用相同的 `CREDENTIAL_ENCRYPTION_KEY`，请同时安全备份；直接替换会导致已有配置和排队任务无法解密。用户密钥在数据库中加密保存，不写入任务公开选项、命令行、浏览器持久化存储或错误响应。

列表附带与用户、URL、密钥和真实返回模型绑定的签名，后端拒绝修改凭据后继续保存旧列表。任务保存加密凭据快照，编辑或删除配置不影响已排队任务。模型配置和凭据均按账号隔离；不同凭据参与缓存身份。

`MODEL_REQUEST_TIMEOUT` 默认 15 秒。错误提示分别涵盖无效密钥、权限不足、错误地址、未支持模型接口、超时、连接或证书失败、限流和异常响应，不包含上游原始错误正文。

默认禁止请求内网和保留地址，并在连接时校验和固定解析 IP。使用本地模型时，管理员可通过 `MODEL_ENDPOINT_ALLOWED_CIDRS` 精确放行网段，或显式设置 `ALLOW_PRIVATE_MODEL_ENDPOINTS=true`；这两项是网络访问控制，不是服务商限制。当前开发机的代理 DNS 使用 198.18.0.0/15，本机忽略的 `.env` 已单独放行该网段。

原来的“服务默认”仍读取管理员显式配置的 OPENAI_BASE_URL、OPENAI_API_KEY 和 DEFAULT_MODEL；它不决定新配置的接口、密钥和可选模型。迁移保留旧方案记录，旧方案需要编辑补填 URL 和密钥后使用。迁移版本为 `0f37a9d2cb61`。

## 真实接口与调用测试

2026-12-03 使用已有 DeepSeek 密钥，通过真实 HTTPS 接口获取到 `deepseek-flash`、`deepseek-v4-pro` 两个模型；未用静态数据替代服务响应。已验证真实无效密钥、错误路径、非法 URL、1ms 网络超时，以及保存后凭据复用、旧列表拒绝和手动模型保存。

从真实列表选择 `deepseek-flash`，经 API、MySQL、Redis、Celery、PDF2ZH 和实际模型请求，成功生成并下载一页中文 PDF，执行 1 次，耗时 49.625 秒。这是单次功能验证，不代表翻译性能基准。其他服务商未进行真实账号验证。

- [真实接口及翻译报告](../backend/benchmarks/results/dynamic-models-live/report.json)
- [实际生成的中文 PDF](../backend/benchmarks/results/dynamic-models-live/translated.pdf)
- [部署验收报告](../backend/benchmarks/results/dynamic-models-live/deployment.json)：Docker 服务实际外部模型获取、加密保存和已保存密钥复用均通过。
- [真实浏览器测试报告](../backend/benchmarks/results/dynamic-models-live/browser.json)：搜索选择、刷新、保存密钥脱敏、保存后测试连接、凭据变更清空、错误提示和手动模型。
- [Python 回归报告](../backend/benchmarks/results/dynamic-models-python.xml)：34 项通过；协议和错误分支使用明确标记的本地 HTTP 合约服务，作为真实外部测试的补充。
- [常规浏览器回归](../backend/benchmarks/results/frontend-playwright.json)：7 项通过；其任务生命周期使用显式 FakeTranslator，不能作为真实翻译证据。

复现真实全链路：在测试 MySQL/Redis 可用、已配置密钥和 Base URL 后先进入 `backend`，再运行 `uv run --extra engine python scripts/verify_dynamic_models.py`。该命令会发起真实生成并消耗额度。真实浏览器用例为 `frontend/tests-live`，关闭 trace、截图和录像，避免凭据进入附件。

## 宽屏布局

此前右侧留白由遗留的浏览器设备模拟视口与内容宽度限制共同造成，已取消模拟并移除主内容宽度上限。1920px 宽屏与 390px 手机布局已有浏览器回归覆盖，检查结束不保留设备模拟。
