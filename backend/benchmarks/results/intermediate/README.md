# 中间复测

已启用认证短 Session、缓存快路径和 HTTPX trust_env=false，但尚未将 FastAPI 数据库依赖设置为 scope=function。

100 并发缓存场景仍出现 29 个 503；保留完整 summary.json 和 requests.jsonl。其余结果也原样保留。进一步定位到请求级 Session 在响应中间件等待线程池记录指标时仍持有连接，修复为函数级释放。最终结果位于上一级目录。
