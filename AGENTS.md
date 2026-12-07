# PaperTrans 开发约定

使用 Python 3.12、uv 和 Ruff。业务状态以 SQL 数据库为准，Redis 不承担最终一致性约束。
生产翻译必须使用 PDF2ZH，tests.fake 仅可用于显式测试模式。
修改任务调度时必须验证重复投递、租约过期、取消和旧执行者回写。
不得记录 token、密码、API Key 或文档正文。性能结果须保存原始数据并标明环境。
