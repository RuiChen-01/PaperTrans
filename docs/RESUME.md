# PaperTrans 简历项目描述

以下数字来自 `backend/benchmarks/results/final/`。基准为 Windows 单机、单 Uvicorn、MySQL/Redis 容器及 Celery solo + 文件复制测试翻译器，属于有限突发测试。不要将其写成真实模型翻译吞吐或线上用户规模。

## Python 后端实习方向

**PaperTrans 异步学术论文翻译服务｜个人项目｜Python、FastAPI、MySQL、Redis、Celery、Docker**

- 独立实现 PDF 上传校验、JWT 认证、异步任务管理、SSE 阶段推送和授权下载，封装开源 PDF2ZH 引擎，形成上传到结果获取的后端链路。
- 以文档摘要与翻译配置构建用户级幂等键，结合 MySQL 唯一约束、用户行锁和 Redis 令牌锁控制重复提交与活跃任务配额；缓存复用前校验实际结果文件。
- 实现数据库待投递记录、定期补投、Worker 租约心跳及执行令牌隔离，处理消息重复消费、任务取消和崩溃恢复，并采用有上限的指数退避重试。
- 完成真实 MySQL/Redis/Celery 集成验证及 10/30/50/100 并发 HTTP 基准：760 次提交全部成功，380 次重复请求复用同一任务；100 并发新任务提交 44.01 QPS，P95 3.67 秒。测试不包含真实模型翻译。

## AI 应用开发实习方向

**PaperTrans 学术 PDF 翻译后端｜个人项目｜FastAPI、PDF2ZH、OpenAI 兼容 API、Celery**

- 将开源 PDF2ZH 集成为可追踪的异步服务，支持语言/模型配置、任务查询、阶段流式推送和结果缓存，自主实现业务编排与资源授权。
- 使用统一 Translator 接口与隔离子进程调用真实引擎，处理超时、退出码、取消、进程树清理及密钥环境隔离，将上游限流重试纳入业务重试上限。
- 区分引擎调用、任务状态与外部模型费用语义，通过任务代次和租约令牌阻止旧执行者覆盖新结果；保留外部模型调用可能重复的实际边界。
- 建立独立离线测试替身和真实服务集成测试；381 个测试翻译任务全部完成，保留 HTTP 原始样本与任务级端到端耗时。另已通过真实 API 动态模型获取与一页 PDF 翻译验证，功能结果与替身性能记录分开保存。

## 可复制 LaTeX

使用支持中文的 XeLaTeX/ctex 环境。后端方向：

```latex
\textbf{PaperTrans 异步学术论文翻译服务}\hfill 个人项目\\
\textit{Python / FastAPI / MySQL / Redis / Celery / Docker}
\begin{itemize}
  \item 实现 PDF 上传校验、JWT 认证、异步任务管理、SSE 阶段推送及授权下载，封装开源 PDF2ZH 翻译引擎。
  \item 基于文档摘要和配置生成幂等键，结合 MySQL 唯一约束、用户行锁及 Redis 令牌锁，实现用户级缓存复用和并发任务配额。
  \item 实现数据库待投递记录、定期补投、租约心跳及执行令牌隔离，支持有限指数退避重试、任务取消和 Worker 异常恢复。
  \item 实际 HTTP 突发测试覆盖 10/30/50/100 并发，760 次提交全部成功；100 并发新任务提交 44.01 QPS、P95 为 3.67 秒。采用测试翻译器，不代表真实模型性能。
\end{itemize}
```

AI 应用方向：

```latex
\textbf{PaperTrans 学术 PDF 翻译后端}\hfill 个人项目\\
\textit{FastAPI / PDF2ZH / OpenAI-compatible API / Celery}
\begin{itemize}
  \item 将开源 PDF2ZH 封装为异步服务，自主实现文档与配置缓存、任务状态管理、用户授权及 SSE 阶段推送。
  \item 通过统一 Translator 接口和隔离子进程调用引擎，实现超时、取消、进程清理和密钥隔离，统一控制业务重试次数。
  \item 以任务代次和租约令牌隔离旧消息及旧执行者，建立独立测试替身与真实 MySQL/Redis/Celery 集成验证，381 个测试任务全部完成。
\end{itemize}
```

## 面试时的准确表述

可以说“自主实现翻译服务的后端工程机制”，不应说“自主研发保留公式的 PDF 翻译算法”。可以报告特定环境下的实际基准，不应泛化为生产容量、长期稳态性能或真实论文处理速度。当前未执行真实模型端到端测试，不填写译文质量、模型成本节省比例或真实论文翻译成功率。
