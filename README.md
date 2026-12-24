# 电商智能客服系统

**双服务导读** · [架构、数据流与 8 张流程图](docs/architecture.md) · [按接口和方法定位源码](docs/methods.md)

用户先说“想买台电脑”，又补充“预算五千”，等 AI 开始回答后改口“预算八千”。**系统怎样保留前两句话，又避免把五千元的推荐发给用户？** 这个例子贯穿两个服务，也适合作为第一次读代码的起点。

[快速体验](#快速体验) · [跟踪一条消息](#跟踪一条消息) · [两个服务的接口约定](#两个服务的接口约定) · [运行与调试](#运行与调试) · [验证清单](#验证清单) · [开发记录](#开发记录)

| 服务 | 负责的问题 | 从哪里开始读 |
| --- | --- | --- |
| [customer-service](customer-service/) | 谁在说话，何时发起推理，结果是否仍然有效，如何通知用户或交给人工 | [ChatService](customer-service/mj/app/services/chat.py) → [AIWorker](customer-service/mj/workers/ai.py) |
| [ai-service](ai-service/) | 如何把历史与当前输入组织成模型消息，如何执行 Agent 并记录运行轨迹 | [内部路由](ai-service/mj/app/routers/run.py) → [AgentExecutor](ai-service/mj/agent/harness/run/executor.py) → [上下文构建](ai-service/mj/agent/harness/run/context.py) |

**当前进度**　客服侧已有消息接入、轮次调度、实时通知和人工工单逻辑。Mock 的普通回答与转人工分支已做进程内请求验证。真实 AI 服务已有路由、主备模型配置、上下文与轨迹记录代码，仍有[待修问题](#当前限制)，尚未验证模型端到端回复。

## 快速体验

先单独调用 [Mock AI](customer-service/mj/mock_ai/app.py)，观察客服服务期望的返回值。此练习不需要 PostgreSQL、Redis 或模型密钥。两个服务都声明 Python ≥ 3.12，分别维护 `pyproject.toml`、`uv.lock` 和虚拟环境。以下命令使用 PowerShell，每个新终端都从仓库根目录开始。

**终端 A**　安装客服依赖，启动本地 Mock。

```powershell
Set-Location .\customer-service
uv sync --frozen
.\.venv\Scripts\python.exe -m uvicorn mj.mock_ai.app:app --host 127.0.0.1 --port 8002
```

**终端 B**　发送两次请求，对比 `reply_type`。

```powershell
$uri = 'http://127.0.0.1:8002/internal/v1/agent/runs'
foreach ($text in '预算八千，推荐一台电脑', '我要转人工') {
    $body = @{
        conversation_id = 'conv_demo'
        current_messages = @(@{ type = 'text'; content = @{ text = $text } })
        history_messages = @()
    } | ConvertTo-Json -Depth 6
    Invoke-RestMethod -Uri $uri -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
}
```

预期依次得到 `ANSWER` 和 `REQUEST_HANDOFF`。Mock 只检查最后一条当前消息。直接调用它不会建工单、写入聊天记录或触发模型推理。要看到工单变化，需要经过客服接口。

## 跟踪一条消息

```mermaid
sequenceDiagram
    participant U as 用户端
    participant C as Customer Service
    participant D as 客服 PostgreSQL
    participant W as AIWorker
    participant A as AI Service 或 Mock
    participant R as RealtimeWorker
    participant P as Redis Pub/Sub
    U->>C: POST /api/v1/chat/messages
    C->>D: 保存用户消息，创建或复用收集轮次
    C-->>U: 204
    W->>D: 领取到期轮次，固定快照并提交
    W->>A: POST /internal/v1/agent/runs
    A-->>W: 返回回答或转人工指令
    W->>D: 查询最新用户消息 ID
    alt 检测到插话
        W->>D: 旧轮次标记 SUPERSEDED，丢弃旧回复
    else 结果仍有效
        W->>D: 保存回复和实时事件，按需创建工单
        R->>D: 查询未发布事件
        R->>P: 发布到用户或客服通道
        P-->>C: 订阅者接收事件
        C-->>U: WebSocket 推送
    end
```

### 第一遍，区分会话、消息和轮次

从 [聊天路由](customer-service/mj/app/routers/chat.py) 进入 [`process_chat()`](customer-service/mj/app/services/chat.py)，对照 [ORM 模型](customer-service/mj/app/models/models.py) 和 [状态枚举](customer-service/mj/app/models/enums.py)。

| 数据表 | 一行记录代表什么 | 调试时看什么 |
| --- | --- | --- |
| `conversations` | 一段会话 | `mode` 决定下一条消息交给 AI 还是客服 |
| `messages` | 一条消息 | `message_id` 用于业务去重，整数 `id` 用于排序和划分消息范围 |
| `conversation_turns` | 一次待调度的推理任务，可多次尝试 | `collect_until`、`snapshot_message_id`、`attempts`、`status` |
| `handoffs` | 一次人工转接 | `status`、`staff_id` 与会话模式是否一致 |
| `realtime_events` | 一条待发布的通知 | `target` 指向通道，`published_at` 表示发布标记 |

一条消息入库并不意味着立即调用模型。`_create_turn()` 只查找 `COLLECTING` 轮次。首条消息设置收集截止时间，默认 800 ms，后续消息复用轮次时不会重置计时。到期意味着可以领取，实际领取前到达的消息也可能被合并。

### 第二遍，推演用户插话

在 [`claim_turn_build_payload()`、`_build_request_payload()` 和 `finish_turn()`](customer-service/mj/app/services/chat.py) 依次打断点。假设上一条有效回复的 ID 为 100。

| 时刻 | 数据变化 | 发给 AI 的当前消息 |
| --- | --- | --- |
| 用户发送 101“买电脑”、102“预算五千” | 两条消息共用 T1，领取后快照为 102 | 101、102 |
| 推理期间收到 103“改成八千” | T1 仍为 `RUNNING`，第三条消息创建 T2，状态为 `COLLECTING` | T1 的请求已经发出 |
| 第一次结果返回 | 最新 ID 103 与快照 102 不同，T1 变为 `SUPERSEDED`，旧回复不入库 | 不推送旧回复 |
| T2 到期并被领取 | 上一次有效回复仍是 100，新快照为 103 | 101、102、103 |
| 第二次结果有效 | T2 变为 `COMPLETED`，假设回复 ID 为 104 | 下一轮从 104 之后开始 |

**为什么不需要用户再发第四条消息？** 第三条消息已经创建 T2。[Worker 循环](customer-service/mj/workers/ai.py) 会继续领取任务。消息表没有固定的 `turn_id`，查询按同一会话中“最后一条非用户消息 ID < 消息 ID ≤ 本轮快照 ID”重建输入。旧结果被丢弃，但已发生的推理开销仍然存在。

### 第三遍，进入 AI 服务

1. [内部依赖](ai-service/mj/app/dependencies.py) 校验服务令牌与用户身份，从 `app.state` 获取 Agent，构造请求级执行器。[应用启动逻辑](ai-service/mj/app/app.py) 负责创建共享 Agent。
2. [上下文构建](ai-service/mj/agent/harness/run/context.py) 将历史中的 `USER` 转成 `HumanMessage`，其他角色转成 `AIMessage`。客服侧最多发送 30 条历史，AI 侧再按条数、字符预算和起始角色裁剪。默认 12,000 是历史字符数，并非模型 Token 上限。
3. 本轮多条输入按顺序编号，合成一条 `HumanMessage`。用户令牌通过 `RequestContext` 传递，便于工具使用，避免把凭据拼进对话文本。
4. [Agent 工厂](ai-service/mj/agent/agent.py) 和 [模型适配器](ai-service/mj/agent/llm/adapter.py) 配置主模型和备用模型。模型回退发生在 AI 服务内部，整轮请求失败后的延迟重试由客服侧处理。
5. [执行器](ai-service/mj/agent/harness/run/executor.py) 在推理前写入 `RUNNING` 轨迹，设计上随后记录结果、模型、耗时和用量。[数据模型](ai-service/mj/app/models/models.py) 中 `agent_traces` 记录一次运行，`agent_tool_calls` 通过 `trace_id` 关联工具调用。工具调用落库仍待验证。

**复盘问题**　一次 Agent 执行成功，为什么用户仍可能看不到该结果？对照两个服务各自记录的状态，检查是否出现插话、事件未发布或用户离线。当前内部请求只带 `conversation_id` 和消息列表，单凭会话 ID 无法唯一对应某轮重试。

### 第四遍，跟踪通知和人工接管

[实时事件服务](customer-service/mj/app/services/realtime.py) 与回复共用数据库事务。[RealtimeWorker](customer-service/mj/workers/realtime.py) 发布后标记事件，[WebSocket 路由](customer-service/mj/app/routers/realtime.py) 负责转发。发布成功后若标记失败，重试可能重复发布。在线订阅也不能证明客户端已收到，重连时可通过历史接口核对消息。

| 操作 | 会话模式 | 工单状态 | 下一条用户消息 |
| --- | --- | --- | --- |
| 正常聊天 | `AI` | 无活跃工单 | 创建或复用 AI 轮次 |
| AI 返回转人工指令或失败达到上限 | `QUEUED` | `WAITING` | 通知客服通道 |
| 客服接单 | `HUMAN` | `ACTIVE` | 通知客服通道 |
| 客服结束服务 | `AI` | `RESOLVED` | 重新进入 AI 轮次 |

对照 [工单路由](customer-service/mj/app/routers/admin.py) 和 [AdminService](customer-service/mj/app/services/admin.py)，观察接单时如何在同一事务里修改工单、会话、提示消息与实时事件。已在部分会话和工单查询中使用 `FOR UPDATE`，多 Worker 竞争及异常恢复仍需单独测试。

## 两个服务的接口约定

| 调用方 | 入口 | 观察点 |
| --- | --- | --- |
| 用户端 | `POST /api/v1/chat/messages` | 发送 `message_id`、`type`、`content`，204 表示请求已处理，回复另行推送 |
| 用户端 | `GET /api/v1/chat/history` | 返回当前会话 ID、模式和用户历史消息 |
| 用户端、客服端 | `WS /api/v1/realtime` | 建连后先发 `{"token":"<JWT>"}`，用户按 ID 订阅，客服订阅 `staff` |
| 客服端 | `GET /api/v1/handoffs` | 查询等待与处理中的工单 |
| 客服端 | `GET /api/v1/handoffs/{handoff_id}/messages` | 查询对应会话，注意下文的数据隔离问题 |
| 客服端 | `POST /api/v1/handoffs/{handoff_id}/accept`、`/messages`、`/resolve` | 同一工单路径下依次接单、回复、结束，回复体为 `{"text":"您好"}` |
| AIWorker | `POST /internal/v1/agent/runs` | 真实服务校验 `Authorization: Bearer <JWT>` 与 `X-Internal-Service-Token` |

[请求模型](ai-service/mj/app/schemas.py) 将内部载荷拆为会话 ID、本轮消息、历史消息。历史需要角色，当前输入默认来自用户。

```json
{
  "conversation_id": "conv_demo",
  "current_messages": [
    {"type": "text", "content": {"text": "我想买一台电脑"}},
    {"type": "text", "content": {"text": "预算五千"}},
    {"type": "text", "content": {"text": "改成八千"}}
  ],
  "history_messages": [
    {"role": "USER", "type": "text", "content": {"text": "你好"}},
    {"role": "AI", "type": "text", "content": {"text": "想了解哪类商品？"}}
  ]
}
```

客服侧读取 `reply_type`。普通回答示例为 `{"reply_type":"ANSWER","text":"主要用来办公还是游戏？"}`。转人工时还需提供工单摘要，例如 `{"reply_type":"REQUEST_HANDOFF","text":"正在为您转接","summary":"用户主动申请人工服务"}`。这是 Mock 已提供、真实执行器需要对齐的返回格式。

## 运行与调试

### 客服服务与 Mock 联调

两个服务都有名为 `mj` 的顶层包，请分别在各自目录中使用对应的虚拟环境。客服服务需要可访问的 PostgreSQL、Redis 和已建好的客服表。使用独立测试库与测试身份，避免把真实会话交给 Mock。

> [客服数据库脚本](customer-service/mj/infrastructure/db.py) 和 [AI 数据库脚本](ai-service/mj/infrastructure/db.py) 的 `init_db()` 都会先执行 `drop_all`。直接运行这两个脚本会删表重建。已有数据的数据库不要执行。

按 [客服配置](customer-service/mj/common/settings.py) 在 `customer-service/.env` 中设置以下变量，保留已有配置。示例中的占位符需替换为本地测试值。

```dotenv
DATABASE_URL=postgresql+psycopg://<user>:<password>@127.0.0.1:5432/<customer_test_db>
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
API_HOST=127.0.0.1
API_PORT=8000
AI_SERVICE_URL=http://127.0.0.1:8002
JWT_SECRET=<local-signing-secret>
JWT_ALGORITHM=HS256
INTERNAL_SERVICE_TOKEN=<local-service-token>
```

保持 Mock 运行，在新终端启动客服服务。当前 [客服入口](customer-service/mj/main.py) 同时使用 `common` 和 `mj` 导入路径，下面的命令仅在当前终端补充项目路径。

```powershell
Set-Location .\customer-service
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe .\mj\main.py
```

打开 [客服 API 文档](http://127.0.0.1:8000/docs)。[应用生命周期](customer-service/mj/app/app.py) 会启动两个 Worker，单进程调试时无需额外启动。在另一个 PowerShell 窗口中，将已有的本地用户测试令牌设置为环境变量 `TEST_USER_JWT` 后执行下列请求。

```powershell
$headers = @{ Authorization = "Bearer $env:TEST_USER_JWT" }
$body = @{
    message_id = [guid]::NewGuid().ToString('N')
    type = 'text'
    content = @{ text = '我要转人工' }
} | ConvertTo-Json -Depth 5
Invoke-WebRequest -Uri 'http://127.0.0.1:8000/api/v1/chat/messages' -Method Post -Headers $headers -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
```

等 Worker 完成后，用同一用户身份查询 `/api/v1/chat/history`，预期模式为 `QUEUED`。换用客服测试身份查询工单，再按接单、回复、结束的顺序操作。每次新发消息都应生成新的 `message_id`，测试重复投递时才复用原值。

### 真实 AI 服务

从 [环境变量示例](ai-service/.env.example) 和 [AI 配置](ai-service/mj/common/settings.py) 核对 `AI_DATABASE_URL`、主备模型地址与密钥。两个服务的 `JWT_SECRET`、`JWT_ALGORITHM`、`INTERNAL_SERVICE_TOKEN` 需要匹配。`AI_SERVICE_URL` 指向 AI 服务的基础地址。仅在本地环境提供真实凭据。

Mock 和真实服务若都使用 8002，需先停止 Mock。两个服务都有 `mj` 包，运行时请选择 `ai-service` 自己的解释器。

```powershell
Set-Location .\ai-service
uv sync --frozen
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
# 配置好本地 .env 后运行
.\.venv\Scripts\python.exe -m mj.main
```

也可在 PyCharm 中用 `ai-service/.venv/Scripts/python.exe` 直接运行 [mj/main.py](ai-service/mj/main.py)。启动后打开 [AI API 文档](http://127.0.0.1:8002/docs)，检查 `/openapi.json` 中同时包含 `/internal/v1/agent/runs` 和 `/api/v1/runs`，以区分真实服务与 Mock。接口文档可访问仅验证了启动与路由加载，模型推理仍需另测。

### 当前限制

| 位置 | 当前证据 | 验收目标 |
| --- | --- | --- |
| [客服数据库依赖](customer-service/mj/infrastructure/db.py) | 客服端仍使用单参数 `AsyncGenerator[AsyncSession]`，在 Python 3.12 下有导入风险 | 用客服端解释器单独检查应用导入 |
| [Agent 执行器](ai-service/mj/agent/harness/run/executor.py) | 已使用 `await` 和 `messages`。校验失败后构造了 `standard_messages`，下一次仍传入 `standard_message` | 检查重试输入是否带上上轮消息与纠错原因 |
| [订单工具](ai-service/mj/agent/harness/tool/definitions.py) | [Agent 工厂](ai-service/mj/agent/agent.py) 已加载[工具目录](ai-service/mj/agent/harness/tool/catalog.py) | 用测试订单验证身份传递、工具结果和调用记录 |
| [工单历史](customer-service/mj/app/services/admin.py) | `get_handoff_messages()` 按工单 ID 过滤时缺少工单与会话的关联，可能混入其他会话消息 | 用两个用户的不同工单测试，每个工单只能读到所属会话的消息 |

## 验证清单

先预测结果，再用断点和数据核对。以下是可重复的验证场景，未列为已通过的测试。

| 实验 | 如何操作 | 重点检查 |
| --- | --- | --- |
| 消息去重 | 用相同 `message_id` 顺序发送两次 | 只有一条用户消息。并发重复请求需要另测 |
| 插话 | 在独立 Mock 进程的响应返回前暂停，待 T1 进入 `RUNNING` 后发送第三条消息，再恢复 Mock | T1 作废，T2 包含三条输入，只保存后一条 AI 回复 |
| 失败降级 | 在隔离环境停掉 Mock，再向 AI 模式的会话发消息 | 默认最多尝试 3 次，达到上限后检查 `FAILED`、`QUEUED` 和 `WAITING` |
| 推送失败 | 在本地测试环境暂停 Redis，再恢复订阅与发布 | 检查 `published_at` 和客户端接收情况，区分事件发布与消息送达 |
| 工单闭环 | 触发转人工、接单、人工回复、结束，再发送一条用户消息 | 服务结束后会话回到 `AI`，下一条消息创建或复用收集轮次 |

在客服库中将 `conv_demo` 换成实际会话 ID。先看轮次与消息，再检查事件。事件表没有会话外键，按用户通道与时间核对。

```sql
SELECT id, status, snapshot_message_id, attempts, collect_until
FROM conversation_turns WHERE conversation_id = 'conv_demo' ORDER BY created_at;

SELECT id, message_id, role, created_at
FROM messages WHERE conversation_id = 'conv_demo' ORDER BY id;

SELECT c.mode, h.id, h.status, h.staff_id
FROM conversations c LEFT JOIN handoffs h ON h.conversation_id = c.id
WHERE c.id = 'conv_demo' ORDER BY h.created_at;

SELECT id, target, created_at, published_at
FROM realtime_events
WHERE target = (SELECT user_id FROM conversations WHERE id = 'conv_demo')
ORDER BY id DESC LIMIT 10;
```

使用真实 AI 服务时，在 AI 库单独核对执行轨迹。Mock 不写入这张表。

```sql
SELECT id, status, model_name, input_tokens, output_tokens, latency_ms, created_at
FROM agent_traces WHERE conversation_id = 'conv_demo' ORDER BY created_at;
```

## 开发记录

先更新受影响的正文，再按日期倒序记录行为变化、验证依据和待办。同日合并，纯格式变动不重复记。历史记录使用提交短 ID，未提交的实现明确标注为工作区变更。

| 日期 | 变化 | 验证与下一步 |
| --- | --- | --- |
| 2026-12-23 | 工作区变更：修复 AI 服务直接运行时的包路径和 Python 3.12 下的异步生成器注解 | 脚本和模块两种方式均完成 Agent 初始化，`/docs` 与 `/openapi.json` 均返回 200。空历史可构建一条当前消息，真实推理待验证 |
| 2026-12-21 | `267bb5b` 将两个服务整合到同一仓库，增加 AI 侧上下文、执行器和模型适配代码 | 进程内调用 Mock 的两个分支均返回 200。已复现 AI 服务导入及空历史异常，下一步验证首轮问答 |
| 2026-12-15 | `02870db`、`da938f3`、`a7d8e54`、`c76768b` 涉及会话与工单行锁、WebSocket 鉴权失败关闭、Worker 异常退避和数据库回滚 | 已核对相关代码。并发接单、异常恢复仍需测试 |
