"""内置清单：47 个技术栈 / 约 260 个知识点。

按「技术栈」组织，而不是按课程章节。
来源：`AI应用与智能体开发 v6.0` 大纲提炼（source=outline），
以及岗位必需但大纲未强调的能力（技术栈名带 `+` 前缀 → source=extra）。
"""
from __future__ import annotations

from datetime import datetime

from app.db.connection import query_one, tx

# (技术栈名, 领域, 重要度, 难度, [(知识点, 要点说明), ...])
TECHS: list[tuple] = [
    # ==================== AI 应用与智能体 ====================
    ("提示词工程", "ai_app", 3, 2, [
        ("提示词四要素：角色 / 任务 / 约束 / 输出格式", "缺哪一项，模型就在哪一项上自由发挥"),
        ("提示词工程五大原则", "清晰指令、文本参考、拆分任务、给思考时间、借助外部工具"),
        ("清晰指令的五个技巧", "给角色、定格式、给示例、划边界、定输出结构"),
        ("否定指令陷阱", "说「不要 X」反而强化 X，要给出正向替代"),
        ("少样本示例（Few-shot）设计", "示例质量 > 示例数量，3 个高质量示例通常够"),
        ("结构化输出与 JSON 约束", "Schema 约束 + 解析兜底，别指望模型永远听话"),
        ("思维链与分步推理", "复杂任务先让它列步骤，准确率明显提升"),
        ("提示词的版本管理与 A/B 对比", "固定评测集，逐版回归"),
    ]),
    ("大模型基础", "ai_app", 3, 2, [
        ("LLM / 推理模型 / 多模态模型的区别", "按能力域选型，别拿推理模型做格式转换"),
        ("Token 与上下文窗口", "中文一字约 1-2 token，窗口决定能塞多少材料"),
        ("Token 计费与成本估算", "输入输出分开计价，长上下文成本成倍涨"),
        ("主流模型选型", "DeepSeek / Qwen / GPT / Claude 的定位与差异"),
        ("采样参数 temperature / top_p", "要稳定就调低，要发散就调高"),
        ("大模型幻觉的成因与缓解", "知识缺失 + 强制作答；用检索和约束压制"),
        ("API Key 管理与密钥安全", "禁止硬编码，走环境变量或配置中心"),
    ]),
    ("Coze / Dify", "ai_app", 2, 2, [
        ("可视化平台的能力边界", "适合快速验证与运营侧配置，复杂逻辑仍要写代码"),
        ("工作流编排与变量传递", "节点之间靠变量串起来，先想清楚数据结构"),
        ("插件与工具调用", ""),
        ("知识库文档解析与分段", "段太大召回不准，段太小丢上下文"),
        ("数据库节点的增删改查", "让智能体读写业务数据"),
        ("多渠道发布与线上调试", ""),
    ]),
    ("LangChain", "ai_app", 3, 4, [
        ("LangChain 架构与定位", "统一模型接口 + 可组合链路"),
        ("Models 与 Messages", "Chat / LLM / Embedding 三类，消息分 System/User/AI/Tool"),
        ("PromptTemplate 与模板复用", ""),
        ("Tools 定义与工具调用", "函数签名 + 描述就是给模型的协议"),
        ("Memory 与会话记忆", ""),
        ("LCEL 链式编排与流式输出", "管道符组合 Runnable"),
        ("中间件与运行时上下文", "统一做日志、限流、权限"),
    ]),
    ("LangGraph", "ai_app", 3, 5, [
        ("核心概念 Node / Edge / State", "把智能体当成状态机来写"),
        ("StateGraph 与状态归约", "reducer 决定并发写入怎么合并"),
        ("条件边与路由分支", ""),
        ("循环图与终止条件", "必须显式设上限，否则死循环烧钱"),
        ("ReAct 模式", "思考 → 行动 → 观察 循环"),
        ("Evaluator-Optimizer 模式", "生成者与评审者分离"),
        ("并行化与结果聚合", ""),
        ("checkpointer 持久化与断点恢复", ""),
        ("人类在环 human-in-the-loop", "中断、审批、恢复"),
    ]),
    ("RAG", "ai_app", 3, 4, [
        ("RAG 原理与适用边界", "补知识，不补能力"),
        ("文档加载与解析（Loader）", "PDF / Word / 网页 / 表格各有坑"),
        ("切分策略 chunk 与 overlap", "决定召回质量的第一因素"),
        ("向量化与 Embedding 选型", "中文场景优先中文优化模型"),
        ("向量索引 HNSW / IVF", "召回率与速度的权衡"),
        ("召回 TopK 与元数据过滤", ""),
        ("混合检索与重排 Rerank", "关键词与语义互补，重排显著提质"),
        ("查询改写与多路召回", "用户问得烂，先改写成能检索的问题"),
        ("RAG 评估：召回率 / 忠实度", "不评估就没法优化"),
    ]),
    ("Milvus", "ai_app", 2, 3, [
        ("部署方式与最小可用环境", "Docker 起单机版足够本地开发"),
        ("Collection 与 Schema 设计", ""),
        ("索引类型与参数选择", ""),
        ("插入 / 删除 / 查询的基本操作", ""),
        ("标量过滤与分区", ""),
    ]),
    ("Agent 架构", "ai_app", 3, 4, [
        ("智能体四能力：感知 / 规划 / 记忆 / 工具", ""),
        ("ReAct 循环与工具调用边界", ""),
        ("Plan-and-Execute 模式", "先出计划再逐步执行，适合长任务"),
        ("工具设计原则", "单一职责、描述清晰、参数少"),
        ("短期记忆与长期记忆", ""),
        ("多智能体协作拓扑", "主管制 / 流水线 / 辩论"),
        ("智能体评估方法", "任务成功率 + 人工抽检"),
        ("成本与延迟优化", "能小模型别用大模型，能缓存别重算"),
    ]),
    ("MCP", "ai_app", 3, 3, [
        ("MCP 解决什么问题", "模型与工具解耦的标准协议"),
        ("MCP Server / Client 实现", ""),
        ("把业务接口封装成 MCP 工具", ""),
        ("MCP 与 LangChain / LangGraph 集成", ""),
    ]),
    ("A2A", "ai_app", 2, 4, [
        ("A2A 协议定位", "智能体与智能体之间怎么通信"),
        ("协议核心组件", ""),
        ("智能体间任务委派与回调", ""),
        ("A2A 与 MCP 的分工", "MCP 连工具，A2A 连智能体"),
    ]),
    ("Embedding 与向量检索", "ai_app", 3, 3, [
        ("相似度度量：余弦 / 内积 / 欧氏", ""),
        ("中文 Embedding 模型选型", ""),
        ("向量维度与检索性能", ""),
        ("向量归一化与距离换算", ""),
        ("稀疏向量与混合表示", ""),
    ]),

    # ==================== 后端开发 ====================
    ("Python", "backend", 3, 2, [
        ("变量、数据类型与流程控制", ""),
        ("列表 / 字典 / 集合 / 元组", "选错容器，后面全是补丁"),
        ("推导式与常用内置函数", ""),
        ("函数：参数、返回值、作用域", ""),
        ("面向对象：类、继承、多态", ""),
        ("异常处理与自定义异常", "捕获要具体，别裸 except"),
        ("装饰器与闭包", ""),
        ("迭代器与生成器", "惰性求值，省内存"),
        ("模块、包与虚拟环境", ""),
        ("文件操作与 pathlib", ""),
    ]),
    ("FastAPI", "backend", 3, 3, [
        ("路由与请求处理", ""),
        ("Pydantic 数据校验", ""),
        ("依赖注入机制", ""),
        ("async / await 异步编程", "IO 密集才有效，CPU 密集没用"),
        ("中间件与全局异常处理", ""),
        ("自动生成接口文档（OpenAPI）", ""),
    ]),
    ("Java", "backend", 3, 4, [
        ("语法、数据类型与流程控制", ""),
        ("集合框架：List / Set / Map", ""),
        ("Stream 与 Lambda 表达式", ""),
        ("面向对象：继承 / 多态 / 接口 / 抽象类", ""),
        ("异常体系与 try-with-resources", ""),
        ("泛型与反射", ""),
        ("JVM 内存结构与垃圾回收", "面试必问"),
        ("线程基础与线程池", ""),
    ]),
    ("SpringBoot", "backend", 3, 4, [
        ("自动装配原理", "starter + 条件装配"),
        ("分层架构：Controller / Service / Mapper", ""),
        ("参数接收与 @Valid 校验", ""),
        ("统一响应结果封装", ""),
        ("全局异常处理 @RestControllerAdvice", ""),
        ("配置管理与多环境 profile", ""),
        ("AOP 切面与操作日志", ""),
        ("事务管理 @Transactional 的失效场景", "自调用 / 非 public / 异常被吞"),
    ]),
    ("MyBatis-Plus", "backend", 3, 3, [
        ("集成与基础配置", ""),
        ("BaseMapper 通用 CRUD", ""),
        ("条件构造器 LambdaQueryWrapper", ""),
        ("分页插件", ""),
        ("逻辑删除与字段自动填充", ""),
        ("多表关联查询", ""),
    ]),
    ("Maven", "backend", 2, 2, [
        ("坐标体系与仓库", ""),
        ("依赖传递与冲突排除", "就近原则 + exclusion"),
        ("生命周期与常用插件", ""),
        ("多模块工程划分", ""),
    ]),
    ("Vue3", "backend", 2, 3, [
        ("组合式 API 与 setup", ""),
        ("响应式原理 ref / reactive", ""),
        ("组件通信与插槽", ""),
        ("路由与状态管理", ""),
        ("Element Plus 常用组件", ""),
    ]),
    ("SpringSecurity", "backend", 2, 4, [
        ("认证与授权流程", ""),
        ("JWT 签发与校验", ""),
        ("RBAC 权限模型落地", "用户-角色-权限 三层"),
        ("过滤器链与自定义拦截", ""),
    ]),

    # ==================== 数据与存储 ====================
    ("MySQL", "data", 3, 3, [
        ("表结构设计与字段类型选择", ""),
        ("索引原理与最左前缀", ""),
        ("执行计划 explain 解读", "type / key / rows / Extra 四个字段先看"),
        ("事务与隔离级别", ""),
        ("锁机制与死锁排查", ""),
        ("慢查询定位与优化", ""),
        ("深分页优化", "游标代替大 offset"),
        ("分库分表的基本思路", ""),
    ]),
    ("Redis", "data", 3, 3, [
        ("五种数据结构与适用场景", ""),
        ("持久化 RDB / AOF", ""),
        ("过期策略与内存淘汰", ""),
        ("缓存穿透 / 击穿 / 雪崩", "三种问题三套解法，别混"),
        ("分布式锁与 Redisson", "看门狗续期，Lua 保证原子"),
        ("多级缓存 Caffeine + Redis", ""),
        ("热点 Key 与大 Key 治理", ""),
        ("主从 / 哨兵 / 集群", ""),
    ]),
    ("ElasticSearch", "data", 3, 4, [
        ("倒排索引原理", ""),
        ("索引设计与 mapping", ""),
        ("分词器与中文分词", ""),
        ("查询 DSL 与布尔查询", ""),
        ("聚合分析与排序", ""),
        ("与 MySQL 的数据同步方案", ""),
    ]),
    ("MongoDB", "data", 2, 3, [
        ("文档模型与嵌套结构", ""),
        ("聚合管道 aggregate", ""),
        ("索引与查询优化", ""),
        ("与关系型数据库的取舍", ""),
    ]),
    ("Neo4j", "data", 2, 3, [
        ("图模型：节点、关系、属性", ""),
        ("Cypher 查询语言", ""),
        ("图算法：最短路径 / 中心度", "路线规划、关系推荐"),
        ("适用场景判断", "多层关系查询才值得上图库"),
    ]),
    ("PostgreSQL", "data", 2, 3, [
        ("与 MySQL 的主要差异", ""),
        ("JSONB 与半结构化数据", ""),
        ("用作 AI 应用的会话存储", "LangGraph checkpointer 常用它"),
    ]),

    # ==================== 分布式架构 ====================
    ("SpringCloud", "distributed", 3, 4, [
        ("微服务拆分原则与边界", "按业务域拆，不按技术层拆"),
        ("服务治理组件全景", "注册、配置、网关、限流、事务、调度"),
        ("OpenFeign 声明式调用", ""),
        ("配置中心与动态刷新", ""),
    ]),
    ("Nacos", "distributed", 3, 3, [
        ("注册中心与服务发现", ""),
        ("配置中心与灰度配置", ""),
        ("命名空间与多环境隔离", ""),
        ("健康检查与临时实例", ""),
    ]),
    ("Gateway", "distributed", 3, 3, [
        ("路由与断言配置", ""),
        ("全局过滤器", ""),
        ("统一鉴权与 Token 透传", ""),
        ("网关层限流", ""),
    ]),
    ("Sentinel", "distributed", 3, 3, [
        ("流控规则与 QPS 阈值", ""),
        ("熔断降级策略", ""),
        ("热点参数限流", ""),
        ("规则持久化到 Nacos", ""),
    ]),
    ("Seata", "distributed", 2, 5, [
        ("分布式事务模型 CAP / BASE", ""),
        ("AT 模式原理", "全局锁 + 回滚日志"),
        ("TCC 模式", ""),
        ("幂等与补偿设计", ""),
    ]),
    ("RabbitMQ", "distributed", 3, 3, [
        ("交换机与队列模型", "direct / topic / fanout"),
        ("可靠投递：确认、重试、死信", ""),
        ("延迟消息与订单超时", ""),
        ("消息幂等消费", ""),
        ("消息积压排查", ""),
    ]),
    ("Kafka", "distributed", 2, 4, [
        ("分区、副本与顺序性", ""),
        ("消费组与 offset 管理", ""),
        ("消息可靠性与重复消费", ""),
        ("与 Flink 的流处理组合", ""),
        ("与 RabbitMQ 的选型差异", ""),
    ]),
    ("XXL-JOB", "distributed", 2, 3, [
        ("调度中心与执行器", ""),
        ("任务分片广播", ""),
        ("失败重试与告警", ""),
    ]),
    ("高并发设计", "distributed", 3, 5, [
        ("限流：计数器 / 漏桶 / 令牌桶", ""),
        ("削峰：消息队列缓冲写流量", ""),
        ("异步解耦与最终一致", ""),
        ("幂等设计四种方案", "唯一键 / 状态机 / token / 乐观锁"),
        ("缓存预热与热点隔离", ""),
        ("压测与容量评估", "JMeter 起步，先看瓶颈在哪"),
    ]),

    # ==================== 模型与算法 ====================
    ("BERT", "model", 2, 4, [
        ("双向编码与注意力机制", ""),
        ("文本分类微调实战", ""),
        ("NER 与序列标注（BIO）", ""),
        ("评估指标：准确率 / 召回 / F1", "类别不均衡时只看 F1"),
        ("训练超参与显存估算", ""),
    ]),
    ("LoRA 微调", "model", 3, 5, [
        ("低秩分解原理", "冻结原权重，只训旁路"),
        ("LoraConfig：r / alpha / dropout", ""),
        ("指令微调数据构造（JSONL）", "数据质量决定上限"),
        ("训练超参调优", "学习率、epoch、batch、梯度累积"),
        ("权重保存、合并与加载", ""),
        ("显存优化：梯度检查点 / ZeRO", ""),
    ]),
    ("DPO 偏好对齐", "model", 2, 5, [
        ("偏好对齐解决什么问题", "让输出更符合人类偏好"),
        ("偏好数据构建（chosen / rejected）", ""),
        ("DPO 与 SFT 的关系", "先 SFT 再 DPO"),
    ]),
    ("vLLM 与推理部署", "model", 2, 4, [
        ("PagedAttention 与吞吐提升", ""),
        ("服务化部署与并发压测", ""),
        ("KV Cache 与显存占用", ""),
        ("量化：AWQ / GPTQ / GGUF 取舍", ""),
    ]),
    ("Transformers", "model", 2, 3, [
        ("核心组件：AutoModel / Tokenizer / Trainer", ""),
        ("Tokenizer 分词与截断策略", "max_length / truncation / padding"),
        ("Datasets 数据加载", ""),
    ]),
    ("XGBoost", "model", 2, 3, [
        ("梯度提升树原理", ""),
        ("特征工程与特征重要性", ""),
        ("调参与交叉验证", ""),
        ("模型上线与在线预测", ""),
    ]),

    # ==================== 工程效能 ====================
    ("Git", "devops", 3, 2, [
        ("基础工作流 add / commit / push", ""),
        ("分支策略与合并", ""),
        ("冲突解决", ""),
        (".gitignore 与仓库卫生", "别把依赖、缓存、密钥提交上去"),
        ("回滚：reset / revert / checkout", ""),
    ]),
    ("Linux", "devops", 3, 3, [
        ("文件与目录常用命令", ""),
        ("权限与用户管理", ""),
        ("进程与端口排查", "ps / top / netstat / lsof"),
        ("日志查看技巧", "tail -f / grep / awk"),
        ("systemd 服务与开机自启", ""),
    ]),
    ("Docker", "devops", 3, 3, [
        ("镜像与容器概念", ""),
        ("Dockerfile 与分层缓存", ""),
        ("数据卷与目录挂载", ""),
        ("容器网络互连", "同网络内用容器名互访"),
        ("Docker Compose 编排", "一条命令起整套环境"),
        ("把前后端 + 向量库一起部署", ""),
    ]),
    ("Nginx", "devops", 2, 2, [
        ("反向代理配置", ""),
        ("负载均衡策略", ""),
        ("静态资源与缓存", ""),
        ("HTTPS 证书配置", ""),
    ]),
    ("CI/CD", "devops", 2, 3, [
        ("Jenkins 流水线搭建", ""),
        ("构建产物与版本管理", ""),
        ("灰度发布与回滚", ""),
        ("自动化测试接入", ""),
    ]),
    ("可观测性", "devops", 3, 3, [
        ("日志规范与分级", ""),
        ("ELK 日志收集与检索", ""),
        ("链路追踪（SkyWalking）", ""),
        ("指标监控与告警", ""),
        ("线上问题排查方法论", "看日志 → 看监控 → 复现 → 定位 → 修复 → 复盘"),
    ]),
    ("+ 算法与数据结构", "devops", 2, 3, [
        ("数组与双指针", "面试最高频"),
        ("哈希表与计数", ""),
        ("链表操作", ""),
        ("栈与队列", ""),
        ("二分查找", ""),
        ("排序与复杂度分析", ""),
        ("递归与回溯", ""),
        ("动态规划入门", ""),
    ]),
]


def _seed_settings() -> None:
    from app.config import DEFAULT_SETTINGS

    with tx() as conn:
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
                (key, str(value)),
            )


def ensure_seed() -> dict:
    """首次运行灌入清单；已有技术栈则只补设置项。"""
    _seed_settings()
    existing = query_one("SELECT COUNT(*) AS c FROM tech")
    if existing and existing["c"] > 0:
        return {"techs": 0, "points": 0, "skipped": True}

    from app.config import DOMAIN_COLOR

    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    stats = {"techs": 0, "points": 0, "skipped": False}

    with tx() as conn:
        for order, (name, domain, importance, difficulty, points) in enumerate(TECHS, start=1):
            is_extra = name.startswith("+")
            clean_name = name[2:] if is_extra else name
            cur = conn.execute(
                "INSERT INTO tech(name, domain, color, source, sort_order)"
                " VALUES (?,?,?,?,?)",
                (clean_name, domain, DOMAIN_COLOR.get(domain, "#6C8CFF"),
                 "extra" if is_extra else "builtin", order),
            )
            tech_id = cur.lastrowid
            stats["techs"] += 1
            for pidx, item in enumerate(points, start=1):
                title, detail = item if isinstance(item, tuple) else (item, "")
                conn.execute(
                    "INSERT INTO point(code, tech_id, title, detail, status, importance,"
                    " difficulty, source, archived, created_at, updated_at)"
                    " VALUES (?,?,?,?,0,?,?,?,0,?,?)",
                    (f"T{order:02d}-{pidx:02d}", tech_id, title, detail, importance,
                     difficulty, "extra" if is_extra else "outline", now, now),
                )
                stats["points"] += 1

    return stats
