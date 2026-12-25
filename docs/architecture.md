# 电商客服双服务架构与源码导读

**代码基线 `fac369d`** · 范围为 `customer-service` 与 `ai-service`。下文按源码静态梳理，数值使用代码默认值，实际配置由各服务环境决定。示例 ID、请求和结果用于推演，未作为线上运行记录。

[系统边界](#系统边界) · [订单案例](#订单案例) · [数据模型](#数据模型) · [客服服务](#客服服务) · [智能体服务](#智能体服务) · [人工与实时通信](#人工与实时通信) · [排障与复盘](#排障与复盘) · [逐方法索引](methods.md)

**先记住三个决定。** 客服服务判断谁来处理、什么时候处理。AI 服务判断能依据什么事实回答、允许显示什么操作。客服服务收到结果后，还要判断用户是否已经改口。由此，一次模型调用成功、一次任务完成和用户看到消息，是三个独立的观察点。

## 系统边界

图 1 · 进程与依赖。两个 FastAPI 应用独立启动，各自拥有 `mj` 包、依赖和数据库会话工厂。图中两个数据库表示逻辑归属，实际可以部署在同一 PostgreSQL 实例。

![服务边界](diagrams/services.png)

<details>
<summary>查看图 1 的 Mermaid 源码</summary>

```text
flowchart TB
    U[用户端] -->|发消息与查历史| C
    S[客服端] -->|接单与回复| C
    M[管理端] -->|会话与工单统计| C
    M -->|上传知识与查轨迹| A
    subgraph CS[customer-service · 默认 8000]
      C[FastAPI 路由与业务服务]
      W[AIWorker]
      R[RealtimeWorker]
      WS[WebSocket 转发]
    end
    C <--> D[(客服库)]
    W <-->|领取轮次与结算| D
    R <-->|待发事件与发布标记| D
    R -->|发布| REDIS[(Redis Pub/Sub)]
    REDIS --> WS
    WS --> U
    WS --> S
    W -->|HTTP 请求与响应| A
    subgraph ASV[ai-service · 默认 8002]
      A[内部推理与管理路由]
      E[AgentExecutor]
      T[工具与校验器]
      A --> E
      E <--> T
    end
    E <-->|决策与语义检查| J[Jev]
    E <-->|结构化推理| L[主模型与备用模型]
    T -->|携带用户身份查询| B[外部电商服务]
    A <--> AD[(AI 库)]
    E <--> AD
    T <--> AD
```

</details>

| 入口 | 组装过程 | 生命周期与边界 |
| --- | --- | --- |
| [客服入口](../customer-service/mj/main.py) → [app](../customer-service/mj/app/app.py) | Uvicorn 加载路由与 CORS，`lifespan` 创建两个异步任务 | 两个 Worker 运行在应用进程中。每个 Worker 循环按次创建 session，HTTP 请求经 [Depends](../customer-service/mj/app/dependencies.py) 获取自己的 session |
| [AI 入口](../ai-service/mj/main.py) → [app](../ai-service/mj/app/app.py) | `lifespan` 调用 [create_ai_agent](../ai-service/mj/agent/agent.py)，将共享 Agent 放入 `app.state` | [get_executor](../ai-service/mj/app/dependencies.py) 按请求组合 Agent 和数据库会话。用户令牌与 trace ID 由本次运行单独传递 |
| [Mock](../customer-service/mj/mock_ai/app.py) | 模拟同一个内部 POST 接口，根据最后一条文本决定普通回复或转人工 | 可单独验证客服链路，跳过真实决策、工具和 AI 库。默认端口与真实 AI 服务相同 |

## 订单案例

用户说“帮我取消订单 ORDER_001”。假设订单已付款，用户没有插话，模型选择给出操作入口。下图描述一条允许的路径，模型实际也可能要求澄清或转人工。

图 2 · 从请求到页面入口。图中的数据库写入按提交点划分，跨服务没有共享事务。

![订单请求时序](diagrams/order.png)

<details>
<summary>查看图 2 的 Mermaid 源码</summary>

```text
sequenceDiagram
    actor U as 用户
    participant C as 客服接口
    participant D as 客服库
    participant W as AIWorker
    participant A as AgentExecutor
    participant T as 工具与校验器
    participant B as 电商服务
    participant N as 发布与推送
    U->>C: 发消息，附业务 message_id
    C->>D: 同一事务保存消息与收集轮次
    C-->>U: 204
    W->>D: 领取到期轮次，固定快照并提交
    W->>A: 发当前消息、历史与身份头
    A->>A: 创建轨迹，Jev 判断，构建上下文
    A->>T: 加载订单技能，查询 get_order
    T->>B: GET /orders/ORDER_001
    B-->>T: 订单号、状态、金额等
    T->>T: 用独立会话提交工具调用证据
    T-->>A: JSON 工具结果
    A->>T: 结构化回答，校验证据和动作
    T-->>A: 生成允许的页面入口
    A-->>W: 记录轨迹结果后返回 ANSWER
    W->>D: 核对快照，提交轮次、消息和待发事件
    N->>D: 领取待发布事件
    N-->>U: Redis 经 WebSocket 转发消息与按钮
```

</details>

### 两次 HTTP 请求的区别

1. 用户 → 客服 `POST /api/v1/chat/messages`。用户 JWT 提供身份，客户端提供 `message_id` 用于重复请求识别。返回 204 后仍需等待后台处理。
2. 客服 → AI `POST /internal/v1/agent/runs`。[AIWorker](../customer-service/mj/workers/ai.py) 用会话用户 ID 重新签发用户 JWT，并附 `X-Internal-Service-Token`。AI 侧同时检查内部令牌和 `user` 角色。两个服务需要一致的 JWT 参数及内部令牌。电商请求使用用户 Bearer 令牌。

下例是第二次请求的 [AgentRunPayload](../ai-service/mj/app/schemas.py)。历史保留角色，当前多条输入保持顺序。快照和轮次 ID 留在客服侧。

```json
{
  "conversation_id": "conv_demo",
  "history_messages": [{"role":"USER","type":"text","content":{"text":"你好"}},{"role":"AI","type":"text","content":{"text":"请问需要什么帮助？"}}],
  "current_messages": [{"type":"text","content":{"text":"我想取消订单"}},{"type":"text","content":{"text":"ORDER_001"}}]
}
```

[AgentOutput](../ai-service/mj/agent/llm/output.py) 是模型提出的结构化候选。校验通过后，[build_result](../ai-service/mj/agent/harness/validator/validator.py) 统一返回 `reply_type / text / summary / choices / page_action`。模型提供动作码与资源 ID，服务端生成 `label / description / href`。**当前双服务在此处只交付页面入口，未执行取消订单的写请求。** 最终操作仍应由业务系统再次核对身份和订单状态。

| 条件 | 返回类型 | 客服服务接下来的动作 |
| --- | --- | --- |
| 已有足够依据 | `ANSWER` | 保存文本与可选页面动作 |
| 缺少目标，如“我要取消订单” | `CLARIFY` | 保存澄清文本。成功调用 `list_orders` 时可附最多 3 个订单候选，用户选择形成下一次输入 |
| 无法提供可靠结果 | `DECLINE` | 作为有效 AI 回复入库，无自动建单 |
| 用户请求人工、情绪触发或模型建议转接 | `REQUEST_HANDOFF` | 用 `summary` 建工单，切换队列，通知用户和客服 |

## 数据模型

图 3 · 持久化关系。实线表示代码声明的外键，虚线表示业务关联。事件没有指向具体消息的外键。

![数据关系](diagrams/data.png)

<details>
<summary>查看图 3 的 Mermaid 源码</summary>

```text
flowchart LR
    subgraph DB1[客服库]
      C[conversations] -->|conversation_id| M[messages]
      C -->|conversation_id| T[conversation_turns]
      C -->|conversation_id| H[handoffs]
      T -.->|snapshot_message_id| M
      M -.->|内容与目标通道| R[realtime_events]
    end
    subgraph DB2[AI 库]
      A[agent_traces] -->|trace_id| K[agent_tool_calls]
      Q[knowledge_chunks] -.->|知识查询结果| K
    end
    C -.->|conversation_id| A
```

</details>

| 表 | 一行代表什么 | 写入方及查询依据 |
| --- | --- | --- |
| `conversations` | 连续会话 | 创建或复用，按 `user_id` 找有效会话。模式和 `last_active_at` 决定分流与超时 |
| `messages` | 一条 USER / AI / HUMAN 消息 | `message_id` 是业务唯一键，整数主键 `id` 用于排序与快照。`content` 保存文本、对象或完整 AI 结果 |
| `conversation_turns` | 一组待处理输入的调度记录 | `collect_until` 决定可领取时间，`attempts` 统计领取次数，`snapshot_message_id` 记录输入上限 |
| `handoffs` | 一次人工服务 | 保存摘要、用户、会话、接单客服与状态。会话可先后关联多张工单 |
| `realtime_events` | 向某个通道发布的一条通知 | 保存 `target / data / published_at`。同时通知两端时会有两条 |
| `agent_traces` | 一次进入执行器的运行 | `conversation_id`、状态、模型、提示词版本、耗时、用量、结果。客服重发请求可能产生新轨迹 |
| `agent_tool_calls` | 一次经执行器处理的工具调用 | `trace_id` 关联轨迹，`tool_call_id` 关联模型调用，另存工具名、参数、结果、成功标记和耗时 |
| `knowledge_chunks` | 当前实现中一次上传的 PDF 全文 | 文件名、正文、创建时间，由管理员上传，知识工具读取 |

[客服模型与索引](../customer-service/mj/app/models/models.py) · [AI 模型](../ai-service/mj/app/models/models.py)

**关联边界**　一个用户最多一个处于 AI、QUEUED 或 HUMAN 的会话。每个会话最多一张未结束工单、一个 COLLECTING 轮次和一个 RUNNING 轮次，后两者可同时存在。消息按范围归入推理输入，未固定绑定轮次。跨库只能按会话和时间缩小范围，无法仅用 `conversation_id` 唯一还原某次重试。

## 客服服务

图 4 · [ChatService](../customer-service/mj/app/services/chat.py) 与 [AIWorker](../customer-service/mj/workers/ai.py) 怎样交接任务。

![消息调度与结算](diagrams/turn.png)

<details>
<summary>查看图 4 的 Mermaid 源码</summary>

```text
flowchart TD
    I[process_chat] --> A{message_id 已存在}
    A -->|是| R[返回 204]
    A -->|否| B[查找或创建会话，保存消息]
    B --> C{会话模式}
    C -->|人工或排队| D[写客服通知并提交]
    C -->|AI| E[复用或创建 COLLECTING 并提交]
    E --> R
    D --> R
    E -.->|轮询到期任务| F[领取并提交 RUNNING 和快照]
    F --> G[调用 AI 服务]
    G --> H{结算时快照仍有效}
    H -->|否| S[SUPERSEDED 丢弃旧结果]
    H -->|是| J{调用是否异常}
    J -->|异常且可重试| K[退回 COLLECTING 延迟执行]
    K --> F
    J -->|异常次数达到上限| L[FAILED 创建人工工单]
    J -->|正常| M[COMPLETED 检查回复类型]
    M -->|请求人工| N[建工单并进入 QUEUED]
    M -->|其他类型| O[保存 AI 消息与实时事件]
    N --> O
    L --> O
```

</details>

### 一条消息如何变成一次推理

- `process_chat` 先查重复消息。`_get_create_conversation` 锁定已有会话，访问时检查 AI 空闲超时，默认 30 分钟。已超时则关闭并新建。`get_chat_history` 返回用户跨会话的历史和当前模式，模型上下文只取当前会话。
- `_create_turn` 只查收集中任务。默认 800 ms 从首次创建开始算，后续输入不重置计时器。到时只表示可领取，实际领取前仍可能合并消息。
- `claim_turn_build_payload` 选最早创建的到期任务，锁会话，增加尝试次数。`_get_latest_user_message_id` 取最大用户消息 ID。提交后才发 HTTP，请求推理期间不会一直持有本次会话行锁。
- `_build_request_payload` 取上一次非用户消息之后且不超过快照的消息，更早的最多 30 条按正序组织为历史。`finish_turn` 再查会话与最新用户消息，先检查插话，再处理异常或结果。
- `_save_ai_reply` 写入 AI 消息、更新活跃时间并添加用户事件。排队时另写客服事件，由结算方法统一提交。

### 插话为什么不会丢掉之前的问题

图 5 · 设上次有效回复是 100。用户先说“买电脑”“预算五千”，随后改成八千。

![用户插话处理](diagrams/interruption.png)

<details>
<summary>查看图 5 的 Mermaid 源码</summary>

```text
sequenceDiagram
    participant U as 用户
    participant D as 消息与轮次
    participant W as AIWorker
    participant A as AI 服务
    U->>D: 101、102 共用 T1
    W->>D: T1 领取时快照为 102
    W->>A: 发送 101、102
    U->>D: 插话 103，创建 T2
    A-->>W: 返回旧答案
    W->>D: 最新 103 与 102 不同，T1 作废
    W->>D: 继续轮询，到期后领取 T2
    W->>A: 发送 101、102、103
    A-->>W: 返回新答案
    W->>D: 快照仍为 103，保存回复 104
```

</details>

第三条消息已经创建 T2，无需第四条唤醒。T1 作废时没有新增回复，因此 T2 的查询范围仍从 100 之后开始。保存 104 后，下一轮才从 104 之后开始。旧请求的计算开销仍会发生。

## 智能体服务

图 6 · [AgentExecutor](../ai-service/mj/agent/harness/run/executor.py) 的运行流程。外层管一次请求，内层管推理与业务校验。一次 `ainvoke` 内部还可能有多次模型和工具交互。

![Agent 推理](diagrams/agent.png)

<details>
<summary>查看图 6 的 Mermaid 源码</summary>

```text
flowchart TD
    A[内部服务令牌与用户角色] --> B[提交 RUNNING 轨迹]
    B --> J[Jev 检查当前输入]
    J -->|人工或强烈情绪| H[直接构建转人工结果]
    J -->|继续| C[技能指导与历史裁剪]
    C --> S[按状态筛选工具]
    S --> L[模型调用与备用模型回退]
    L -->|load_skill| K[更新技能状态与指导消息]
    K --> S
    L -->|业务或知识工具| T[执行查询并独立写工具记录]
    T --> S
    L -->|结构化结果| V[Validator 按类型检查]
    V -->|校验失败且还有机会| S
    V -->|通过或业务拒答| X[提交 COMPLETED 与结果]
    H --> X
    V -->|耗尽尝试| F[提交 FAILED 并返回 HTTP 500]
    J -->|外部调用抛错| F
    X --> R[返回客服 Worker]
```

</details>

### 运行过程中谁持有什么信息

| 模块 | 输入与处理 | 影响下一步的结果 |
| --- | --- | --- |
| [Jev](../ai-service/mj/agent/harness/validator/jev.py) | `check_input` 只读当前消息，给出技能、愤怒程度与人工意图。人工评分 ≥ 0.8，或愤怒分 ≥ 1.5，或愤怒分 ≥ 1 且置信度 < 0.5，任一满足即转接 | 可直接跳过主 Agent。否则将识别出的技能交给上下文构建 |
| [context](../ai-service/mj/agent/harness/run/context.py) | 技能指导写入 SystemMessage。历史先取最近 30 条，再从新到旧累计 12,000 个字符，超限停止；有 USER 时去掉其前的记录。USER 转 HumanMessage，其余转 AIMessage | 当前对象格式化为 JSON 文本，多条消息编号拼成一个 HumanMessage。历史预算不覆盖当前输入与工具结果 |
| [agent](../ai-service/mj/agent/agent.py) 与 [adapter](../ai-service/mj/agent/llm/adapter.py) | 组装系统提示、ChatDeepSeek 主模型、ChatOpenAI 兼容备用客户端、工具目录、中间件和结构化输出 | `RequestContext` 携带令牌和 trace ID。`AgentRunState` 携带消息与技能码。Jev 是单独的决策客户端 |
| [scope](../ai-service/mj/agent/harness/middleware/scope.py) | 每次模型调用前按 `request.state.skill_code` 筛选工具，设置 `parallel_tool_calls=False` | 总是开放 `load_skill`。调用后通过 Command 更新技能码并添加 ToolMessage，下一次模型调用才看到相应工具 |
| [ToolExecutor](../ai-service/mj/agent/harness/tool/executor.py) | 执行异步操作，校验 `success/code/message/data`。请求或解析异常转成 `TOOL_CALL_FAILED` | 单独写入 `agent_tool_calls`，把结果序列化为 JSON 交回 Agent。写库本身失败仍可能抛出异常 |
| [Validator](../ai-service/mj/agent/harness/validator/validator.py) | 按 trace ID 读取全部工具记录，检查模型候选 | 返回业务字典，或抛出 `AgentValidatedError` 进入同一次运行的纠错循环 |

**断点提示**　Jev 选中的技能会进入提示消息。但 `_execute_agent` 在首次 `ainvoke` 前又把局部变量 `skill_code` 设为 `None`。观察 `awrap_model_call` 时，区分“模型读到了技能指导”和“中间件已经放开技能工具”。

### 五类技能与八个工具

[技能目录](../ai-service/mj/agent/harness/rule/skill.py) 决定可以展示哪些工具，[工具目录](../ai-service/mj/agent/harness/tool/catalog.py) 负责注册与分类，[工具定义](../ai-service/mj/agent/harness/tool/definitions.py) 负责构造业务参数。六个业务工具通过 [EcommerceClient.get_json](../ai-service/mj/infrastructure/client.py) 访问外部电商服务。

| 技能 | 允许的工具 | 数据来源与业务意义 |
| --- | --- | --- |
| PRODUCT_SERVICE | `search_products`、`get_product` | `GET /products?query=…` 找候选，`GET /products/{id}` 查详情 |
| ORDER_SERVICE | `list_orders`、`get_order` | `GET /orders` 找当前用户订单，`GET /orders/{id}` 提供操作前的订单事实 |
| LOGISTICS_SERVICE | `list_orders`、`get_logistics` | 先确定目标，再查 `GET /orders/{id}/logistics` |
| AFTER_SALES_SERVICE | `list_orders`、`get_order`、`list_after_sales` | 复用订单查询，`GET /after-sales` 可带 `order_id` 过滤 |
| POLICY_SERVICE | `search_knowledge` | 从 AI 库查询平台文档 |
| 所有状态 | `load_skill` | 返回状态更新指令，无电商 HTTP 请求，不经过通用工具落库 |

资源 ID 通过 `normalize_resource_id` 去掉首尾空格、转大写并将连字符替换为下划线。例如 ` order-001 ` 变成 `ORDER_001`。工具范围控制限制模型可选操作，外部服务仍需依据用户身份校验资源归属。

### 回答如何成为可信的页面操作

图 7 · `Validator.validate` 的分支顺序。图中“业务失败”特指工具异常码，业务返回空数据和网络失败的处理不同。

![回复与动作校验](diagrams/validation.png)

<details>
<summary>查看图 7 的 Mermaid 源码</summary>

```text
flowchart TD
    V[读取同一 trace 的调用记录] --> R{回复类型}
    R -->|CLARIFY| C[从成功的订单列表构建候选]
    R -->|REQUEST_HANDOFF| H[要求 summary 非空值]
    R -->|DECLINE| D[拒答]
    R -->|ANSWER| S{有技能但无调用记录}
    S -->|是| E[抛校验异常]
    S -->|否| B{有记录且无业务工具}
    B -->|是| P[直接返回回答文本]
    B -->|否| F{业务工具全部异常}
    F -->|是| D
    F -->|否| A[资源编号 数字 状态核验]
    A --> J[Jev 语义一致性]
    J --> W{存在页面动作}
    W -->|无| P
    W -->|有| G[动作目录 同订单证据 状态白名单]
    G --> O[后端生成页面入口]
    G -->|不通过| E
```

</details>

- **读校验**　[validate_answer](../ai-service/mj/agent/harness/validator/answer.py) 递归收集工具参数和结果中的字符串、数字，对照回答中的资源编号、带单位数值、状态词。参数本身也在证据集合里，命中编号不能独立证明订单存在。`check_output` 再把工具数据和回答交给 Jev，语义一致性低于 0.5 时要求纠错。只有知识工具记录时会提前返回，跳过这两层检查。
- **动作校验**　[validate_page](../ai-service/mj/agent/harness/validator/action.py) 需要同一订单的成功 `get_order` 记录。取消和改址只允许 `paid / pending_shipment`，售后另允许 `shipped / completed`。[build_page](../ai-service/mj/agent/harness/rule/action.py) 使用服务端模板生成地址，例如 `/me/orders/ORDER_001/cancel`。订单列表不能代替详情证据。
- **纠错边界**　`AGENT_MAX_ATTEMPTS` 默认 2，包含首次尝试。当校验抛出 `AgentValidatedError` 且仍有尝试机会时，执行器在上轮返回的消息后追加一条说明失败原因的 `HumanMessage`，将更新后的 `standard_messages` 和上轮技能码传给下一次 `ainvoke`。最后一次仍未通过时，执行器向外抛出异常。一次轨迹内按 trace 汇总证据，可能包含多次尝试的记录。

### 知识与运行管理

[管理路由](../ai-service/mj/app/routers/admin.py) 调用 [AI AdminService](../ai-service/mj/app/service/admin.py)，依赖管理员身份。

- `upload_knowledge` 读取 PDF 字节，提取各页文本并拼接，一份文件写入一条 `knowledge_chunks`。`search_knowledge` 管理接口列出记录；同名 Agent 工具将 query 写入参数后调用 `search_kb()`。目前按时间读取全部文档，未按 query 筛选、向量召回或重排。
- `get_runs` 取最近 20 条轨迹；`get_run` 返回单条结果与工具摘要。展示字段 `state` 优先取回复类型，再取执行状态。`get_metrics` 统计次数、平均延迟及输入输出 Token 总和。`_summary__tokens` 汇总模型回调，Jev 前检返回的用量没有并入该统计。

## 人工与实时通信

图 8 · [工单服务](../customer-service/mj/app/services/admin.py) 管理一次接管，会话状态决定后续消息路由。

![人工接管](diagrams/handoff.png)

<details>
<summary>查看图 8 的 Mermaid 源码</summary>

```text
stateDiagram-v2
    [*] --> AI
    AI --> QUEUED: 请求转人工或失败达到上限，建 WAITING 工单
    QUEUED --> HUMAN: 接单，工单 ACTIVE
    HUMAN --> AI: 结束，工单 RESOLVED
    AI --> CLOSED: 空闲超时后再次访问
    CLOSED --> [*]
```

</details>

- `create_handoff` 只把工单加入会话，调用方提交。`get_handoffs` 读 WAITING 和 ACTIVE。`accept_handoff` 锁定工单和会话，已接入则抛 409，否则记录 staff ID 并切换模式。
- `reply_messages` 与 `resolve_reply` 复用 `_save_human_reply` 保存人工消息、刷新活跃时间并通知用户。排队和人工模式下用户发消息会通知 `staff`，不再创建 AI 轮次。结束后无需新建会话。
- [add_event](../customer-service/mj/app/services/realtime.py) 将 `conversation_mode / role / content` 和目标通道加入当前事务。[RealtimeWorker](../customer-service/mj/workers/realtime.py) 选最早未发布记录，发送 JSON 后再标记。Redis 错误时保留未发布状态。
- [WebSocket](../customer-service/mj/app/routers/realtime.py) 接受连接，读首帧 `{"token":"<JWT>"}`。认证失败关闭 1008，普通用户订阅用户 ID，非用户分支订阅 staff。`forward_event` 收 Redis 消息，`disconnected` 等待客户端断开；任一结束后取消另一任务。
- 发布与标记之间中断可能重复发布。用户离线时也可能错过消息。`published_at` 只能证明发布步骤已标记，不能证明浏览器收到。可通过历史接口恢复已保存消息。

## 排障与复盘

| 现象 | 先看哪里 | 判断依据 |
| --- | --- | --- |
| HTTP 204 后没有回复 | 会话模式 → 轮次状态 → 用户消息快照 | QUEUED/HUMAN 会通知客服。COLLECTING 检查到期时间，RUNNING 看 Worker，SUPERSEDED 查下一轮 |
| AI 轨迹完成但用户没看到 | 客服轮次 → messages → realtime_events → WebSocket | 先排除插话作废，再查发布和订阅。不要把 AI 轨迹直接当作用户已收到 |
| 反复请求后转人工 | 区分 Jev、模型回退、校验重试和客服侧整轮重试 | Jev 前置失败可能根本没调用主模型。客服默认最多领取 3 次，失败后延迟 2 秒；Worker 循环自身异常另做指数退避 |
| 有订单但没有按钮 | 工具详情、资源 ID、订单状态、候选动作 | 对比 `list_orders` 和 `get_order`，已发货不满足取消条件 |
| 知识回答与问题无关 | `search_knowledge → search_kb` | 检查实际返回的文档集合，以及仅知识记录时的校验短路 |

按以下顺序核对一次请求。先在客服库执行第一组，再在 AI 库执行第二组。替换会话 ID，结合时间窗口对照；SQL 仅读取状态与元数据。

```sql
SELECT c.mode, t.id, t.status, t.snapshot_message_id, t.attempts, t.created_at
FROM conversations c JOIN conversation_turns t ON t.conversation_id = c.id
WHERE c.id = 'conv_demo' ORDER BY t.created_at DESC;

SELECT id, role, created_at FROM messages
WHERE conversation_id = 'conv_demo' ORDER BY id DESC LIMIT 12;
```

```sql
SELECT t.id, t.status, t.created_at, t.latency_ms, c.tool_name, c.success
FROM agent_traces t LEFT JOIN agent_tool_calls c ON c.trace_id = t.id
WHERE t.conversation_id = 'conv_demo' ORDER BY t.created_at DESC, c.created_at;
```

### 代码边界与验证建议

1. **工单隔离**。`get_handoff_messages` 引用 Handoff.id 却未将工单和会话关联。用两个用户的不同工单做隔离测试。接单、回复和结束还要验证状态及客服归属。客服统计路由的两个参数目前均为 AdminServiceDep，缺少对应的管理员角色依赖。
2. **任务并发**。已有会话和工单行锁，初选轮次及实时事件未做原子抢占。可在测试库用两个 Worker 同时领取；再模拟进程在 RUNNING 提交后退出，观察是否能自动恢复。不要直接在真实业务库执行两边 `init_db`，当前函数会先删表。
3. **观测口径**。工具执行器将起始时间先取整，会引入接近一秒的误差。对照工具耗时和模型延迟时先核实计时方式。不要将当前计数当作完整模型账单。
4. **复述练习**。先画图 2，再回答三个问题：为什么第三条消息会重带前两条？为什么成功的 Agent 结果仍会被丢弃？为什么客服可以展示取消按钮却不能声称订单已取消？分别用快照、两级状态和订单证据回答。
