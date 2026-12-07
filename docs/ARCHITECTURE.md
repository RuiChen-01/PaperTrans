# 系统架构与一致性设计

Python 源码、脚本、测试和基准现位于 `backend/`；文中的 Python 相对路径及 uv 命令均以该目录为工作目录。

## 责任划分

API 负责权限、校验和持久化接受任务；Worker 负责运行引擎；Beat 负责补投和失效租约恢复。SQLAlchemy 同步 I/O 放在 FastAPI 同步端点的线程池中；SSE 使用 async 生成器，数据库查询显式进入线程池。认证使用短生命周期 Session，完成身份查询后立刻关闭，避免高并发请求在依赖阶段占住连接等待后续端点执行。

业务数据库依赖明确采用 `scope="function"`，在端点返回时释放连接，避免响应中间件在线程池记录指标期间仍持有数据库连接。MySQL 采用 READ COMMITTED，配额读取在用户行锁内使用语句级最新快照，不扫描锁定整个活跃任务集合，从而减少与 Worker 更新任务行及索引时的死锁风险。

SQL 数据库是业务事实来源。Redis 是可恢复的协调组件，不作为任务的唯一存储。文件内容在共享本地卷中，数据库仅保存相对路径、SHA-256 和所有者。横向扩展 API/Worker 时必须挂载同一共享存储；跨机器本地磁盘不满足这个条件。

## 数据设计

| 表 | 核心字段 | 约束及用途 |
|---|---|---|
| users | id、username、password_hash | 用户名唯一，用户行用于串行化配额检查 |
| files | user_id、sha256、path、size、name | `(user_id, sha256)` 唯一，同用户去重 |
| tasks | user_id、file_id、cache_key、options、status | `(user_id, cache_key)` 唯一，用户级结果复用 |
| tasks 执行信息 | attempts、generation、lease_token、lease_until | 有限重试、拒绝旧消息、执行者隔离 |
| tasks 调度信息 | next_dispatch、dispatched_at | 可执行时间与再次发布间隔分别记录 |
| tasks 结果信息 | result_path、duration、cache_hits、error | 结果定位与个人业务统计 |

所有 epoch 时间采用 DOUBLE。MySQL FLOAT 对当前 epoch 秒数精度不足，可能将几十秒租约舍入成已过期或过长的时间，不能用于此处。迁移 `86c7206fb53d` 修正这一字段类型。当前实现保留每个逻辑任务的最新状态，不提供完整历史尝试表。

## 上传与缓存

先检查文件名扩展和 MIME，再分块计数、增量 SHA-256、校验 `%PDF-` 和 PDF 解析结果。拒绝加密、空页集合和超过页数上限的 PDF。分块复制限制业务存储大小；反向代理仍应设置请求体上限以限制 multipart 接收阶段的资源消耗。文件名仅用于展示，真实路径由服务器用用户 ID 和摘要构造。所有路径均在 resolve 后验证属于存储根目录。

任务摘要包含 PDF 摘要、语言、模型、引擎/适配器版本、模型 endpoint、输出形式、并行度和翻译器类型。模型服务端在相同模型名下更新权重不能被客户端自动感知，此时应升级 `ENGINE_VERSION` 或模型配置。不同用户不共享结果记录，避免根据文件摘要跨用户读取文档。

已存在活跃任务直接返回该任务。SUCCESS 必须同时存在结果文件才算命中；命中计数通过 SQL 表达式递增。缺失结果时重用逻辑任务 ID，增加 generation 并重新排队。FAILED/CANCELLED 的相同提交返回现状，由显式 retry 端点恢复。

Redis 锁阻止相同新提交大量进入竞争，TTL 为 10 秒，随机令牌 + Lua 比较后删除，避免旧持有者释放新锁。竞争最多等待 2 秒，仍未获得时返回 409。**锁不保证最终正确性**：READ COMMITTED 下的用户行锁串行化配额检查，任务唯一索引保证最终单条逻辑任务。即使 Redis 锁过期或不可用，数据库约束的职责也不改变；Redis 不可用时新提交会返回 503，不绕过限流。

## 消息投递与恢复

提交事务先创建 PENDING 行，再发布 Celery 消息。发送失败仅记录安全事件，已提交的行仍是待投递记录。Beat 每 10 秒扫描到期 PENDING，每次最多 500 条；同一任务扫描发布后设置 dispatched_at，30 秒内不再主动重发。队列消息仍可能重复，不能用“发了一次”推导“执行一次”。

Celery 设置 `acks_late`、`reject_on_worker_lost` 和 prefetch=1；Redis visibility timeout 为业务超时 +120 秒。Worker 消息包含 task_id 和 generation，只有同代次 PENDING 且达到 next_dispatch 的任务能够在行锁内转换为 RUNNING。每次领取产生新的 UUID 租约令牌，attempts 递增。

引擎监测循环每 0.5 秒核验租约/取消并续租，租约默认 45 秒。旧令牌、终态或已过期租约会停止执行。结果校验与最终状态提交前再次锁住任务核验令牌，结果文件名包含令牌，旧执行者不能覆盖新结果。重复消费因此不会重复写成功结果，但网络分区或崩溃时的外部模型请求仍可能重复。

Beat 发现 RUNNING 的 lease_until 过期时，撤销令牌，按 retry_base × 2^(attempts−1) 退避，最多 300 秒。达到默认 3 次尝试后 FAILED。可恢复故障仅包括明确分类的超时、网络、429 和服务端错误；无密钥、无输出、永久引擎故障不会盲目重试。手动重试将 generation 加一，旧消息全部失效。

## 翻译进程与取消

统一 Translator Protocol 接受路径、结果目录、选项和心跳函数。生产实现通过参数列表启动 `python -m app.translators.runner`，不使用 shell。runner 调用固定版本 `translate_stream` 和 ONNX 布局模型，使用 OpenAI 兼容 endpoint。关闭上游对 429 的 100 次装饰器重试，由本项目接管业务尝试次数；SDK 自身的有限网络重试仍受整体超时约束。

密钥经子进程环境传递，不进入命令行或日志。引擎可能保存配置，故为每次执行提供临时 HOME / XDG_CONFIG_HOME。stdout/stderr 丢弃，错误码对外仅暴露安全分类。任务结束清理该目录。超时/取消时 Linux 杀进程组，Windows 使用 taskkill 终止进程树；Linux runner 设置父进程死亡信号，Worker 硬退出时引擎也被内核结束。硬退出遗留目录由 `scripts/cleanup_temp.py` 清理。

## SSE、指标和异常

SSE 每秒读取一次数据库快照；首次连接和重连都返回持久化当前状态。15 秒无变化发送注释心跳，终态关闭流。没有百分比则 progress=null，以 queued/preparing/translating/saving/completed 表示阶段。请求断开由生成器退出清理，没有订阅队列积压。SSE 不承诺事件日志回放；恢复的是当前状态。

API 返回统一 error.code/message/request_id；参数错误不回显输入。SQL/Redis 异常返回 503，未分类异常返回 500。日志仅包含事件、随机 Request ID、安全错误码、任务 ID 和耗时。关闭 Uvicorn access log 可防止 URL 中误带敏感参数进入访问日志。

个人 metrics 接口展示任务状态分布、当前失败原因、累计执行秒数、缓存命中和终态成功率。HTTP 全局累计次数、响应码和总耗时保存在 Redis `api:metrics`，通过受限运维连接读取，不向普通用户暴露其他用户业务数据。指标写入失败不撤销已成功的业务响应。该轻量统计不等价于 Prometheus 全量指标，也不保留每次历史失败原因。
