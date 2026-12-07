# 源码学习指南

Python 源码、脚本、测试和基准现位于 `backend/`；文中的 Python 相对路径及 uv 命令均以该目录为工作目录。

读者前提：熟悉 Python，了解 FastAPI、Redis 和 MySQL。建议先运行离线测试，再启动隔离 MySQL/Redis 服务测试，最后阅读失败恢复流程。

## 建议阅读顺序

1. `app/core/config.py`：环境变量、SecretStr、生产配置约束。理解 `lru_cache` 为什么使配置成为进程级快照。
2. `app/models/entities.py` 和 `migrations/versions/`：先理解实体关系、唯一约束、任务代次及租约，再阅读接口。
3. `app/core/security.py`：Argon2、JWT 的签发和校验，认证查询 Session 为什么短于业务 Session。
4. `app/services/storage.py`：分块哈希、安全文件名、相对路径校验、临时写入和 PDF 解析。
5. `app/services/tasks.py`：摘要、缓存快路径、用户行锁、配额检查和先落库后发送。
6. `app/services/redis_tools.py`：Lua 的原子执行、Redis 服务端时间、令牌锁。
7. `app/workers/jobs.py`：领取租约、心跳、输出提交、失败分类和恢复扫描。
8. `app/translators/pdf2zh.py` 与 `runner.py`：进程隔离、超时、取消、敏感配置清理。
9. `app/main.py`：路由、异常响应、中间件、SSE 和指标。最后读 API 能看到每个入口如何组合前面的规则。
10. `tests/`、`benchmarks/run.py`：区分单元替身、真实基础设施和真实模型三个证据层次。

## 一次完整请求的调用链

`POST files/upload → api_user → current_user → limit → save_upload → validate_pdf → files 唯一约束 → 返回 file_id`。

随后 `POST tasks → TaskCreate → submit → fingerprint → 查询已有任务/有效结果 → submission_lock → users FOR UPDATE → capacity → 提交 PENDING → enqueue → Celery Redis broker`。

Worker 入口为 `translate_task → execute → tasks FOR UPDATE → RUNNING + lease_token → PDF2ZHTranslator.translate → runner.translate_stream → heartbeat → validate_pdf → 最终令牌核验 → SUCCESS`。客户端 `GET events` 每秒通过独立短 Session 查询快照，`download` 再次校验用户和文件。

## 关键实现原理

**幂等性不是一个 Redis SET NX。** `submission_lock` 降低重复提交竞争，`(user_id, cache_key)` 是数据库最终约束；锁过期、重启、网络中断都不能产生两个逻辑任务。generation 则解决已存在逻辑任务再次运行后，队列中旧消息迟到的问题。

**租约不是永久持有的进程锁。** Worker 领取任务后持续续租。取消或恢复器改变令牌后，旧 Worker 即使仍活着也不能提交结果。结果文件名也包含令牌，防止磁盘覆盖绕过数据库检查。可以在 `test_fencing_blocks_old_success` 中观察这一机制。

**提交事务和消息发布不能原子提交。** 本项目选择先提交 PENDING，再发布；Beat 从持久化任务表补投，相当于把待投递字段嵌入任务表。不要把它说成跨 MySQL/Redis 的分布式事务。可以断开 broker，观察数据库记录仍存在，以及恢复后如何补投。

**同步 I/O 与 asyncio 的边界。** 普通同步端点由 FastAPI 在线程池执行。异步 SSE 中调用同步数据库会阻塞事件循环，所以使用 `run_in_threadpool`。认证阶段必须及时释放数据库连接，否则等待连接的线程和等待线程的持有者可能相互阻塞；首轮 100 并发基准暴露了该问题。

**阶段进度和数值进度不同。** 本适配器不承诺精确页面完成比例，API 使用 progress=null 和 stage 字段。SSE 是状态分发机制，不能创造引擎没有提供的信息。

## 动手练习与对应面试知识点

| 实验 | 观察位置 | 知识点 |
|---|---|---|
| 同文件同配置并发提交 | test_concurrent_submission | 唯一索引、锁竞争、幂等 |
| 不同配置并发提交 | capacity 和用户行锁 | 配额检查的竞态、锁顺序 |
| 旧锁令牌释放新锁 | test_real_lua_ownership_and_rate | Lua 原子性、所有者令牌 |
| 模型暂时失败 | test_bounded_retry | 指数退避、重试上限 |
| Worker 租约失效 | test_lost_worker_recovery | 至少一次投递、租约恢复 |
| 取消后马上手动重试 | test_duplicate_and_cancel | generation 防迟到消息 |
| 删除成功结果再提交 | test_cache_invalidation | 元数据与文件一致性 |
| 跨用户下载 | test_unauthorized_and_validation | 对象级授权、404 隐藏资源 |
| Redis/MySQL 异常 | test_infrastructure_errors | 故障分类、错误脱敏 |
| 阅读原始压测样本 | backend/benchmarks/results/ | 尾延迟、QPS 与场景有效性 |

先掌握单机场景的不变量，再考虑 Pub/Sub 通知、对象存储、历史尝试表和队列优先级。每个扩展都应对应实际需求，而不是增加一个没有验证的技术名词。
