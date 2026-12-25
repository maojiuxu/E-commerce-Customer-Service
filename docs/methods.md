# 双服务方法与接口索引

[返回架构与流程图](architecture.md) · [客服服务](#客服服务) · [智能体服务](#智能体服务)

基于 `fac369d` 的业务源码。按文件列出函数、构造器与内部函数，点击方法名跳到定义。路径包含路由前缀。两个服务都提供 `/api/v1/admin/metrics`，调用时要区分端口。Mock 单独运行。

## 客服服务

### app/app.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`lifespan`](../customer-service/mj/app/app.py#L16) | 创建 AIWorker 和 RealtimeWorker 两个后台任务，yield 后由 FastAPI 处理请求 |

### app/dependencies.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`required_staff_role`](../customer-service/mj/app/dependencies.py#L14) | 要求 staff 身份 |
| [`required_admin_role`](../customer-service/mj/app/dependencies.py#L21) | 要求 admin 身份，检查具体路由是否挂载 |
| [`get_admin_service`](../customer-service/mj/app/dependencies.py#L27) | 用请求会话构造 AdminService |
| [`get_chat_service`](../customer-service/mj/app/dependencies.py#L32) | 用请求会话构造 ChatService |
| [`required_user_role`](../customer-service/mj/app/dependencies.py#L37) | 要求 user 身份 |

### app/routers/admin.py

| 方法 | 路由 | 职责与调用关系 |
| --- | --- | --- |
| [`get_handoffs_endpoint`](../customer-service/mj/app/routers/admin.py#L16) | `GET /api/v1/handoffs` | 客服取未结束列表 → get_handoffs |
| [`get_handoff_message_endpoint`](../customer-service/mj/app/routers/admin.py#L23) | `GET /api/v1/handoffs/{handoff_id}/messages` | 按工单查消息 → get_handoff_messages |
| [`accept_handoff_endpoint`](../customer-service/mj/app/routers/admin.py#L31) | `POST /api/v1/handoffs/{handoff_id}/accept` | 取客服 user_id → accept_handoff |
| [`reply_messages_endpoint`](../customer-service/mj/app/routers/admin.py#L40) | `POST /api/v1/handoffs/{handoff_id}/messages` | 将请求体交给 reply_messages |
| [`resolve_reply_endpoint`](../customer-service/mj/app/routers/admin.py#L49) | `POST /api/v1/handoffs/{handoff_id}/resolve` | 按工单结束服务 → resolve_reply |
| [`get_metrics_endpoint`](../customer-service/mj/app/routers/admin.py#L57) | `GET /api/v1/admin/metrics` | 调用客服 get_metrics，当前未使用管理员角色依赖 |

### app/routers/chat.py

| 方法 | 路由 | 职责与调用关系 |
| --- | --- | --- |
| [`chat_endpoint`](../customer-service/mj/app/routers/chat.py#L14) | `POST /api/v1/chat/messages` | 将用户 ID 和消息交给 process_chat，返回 204 |
| [`get_chat_history_endpoint`](../customer-service/mj/app/routers/chat.py#L23) | `GET /api/v1/chat/history` | 根据用户 ID 调用 get_chat_history |

### app/routers/hello.py

| 方法 | 路由 | 职责与调用关系 |
| --- | --- | --- |
| [`get_hello`](../customer-service/mj/app/routers/hello.py#L9) | `GET /hello` | 返回固定测试文本 |
| [`get_db`](../customer-service/mj/app/routers/hello.py#L13) | `GET /get_bd` | 测试查询入口，当前未 await execute，不能据此断定数据库正常 |

### app/routers/realtime.py

| 方法 | 路由 | 职责与调用关系 |
| --- | --- | --- |
| [`realtime_endpoint`](../customer-service/mj/app/routers/realtime.py#L23) | `WEBSOCKET /api/v1/realtime` | 首帧鉴权、按身份订阅，等待转发或断开任务结束后清理 |
| [`forward_event`](../customer-service/mj/app/routers/realtime.py#L59) | 内部函数 | 忽略订阅控制帧，将 Redis 消息写到 WebSocket |
| [`disconnected`](../customer-service/mj/app/routers/realtime.py#L72) | 内部函数 | 持续读取连接，借助断开异常结束等待 |

### app/services/admin.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`__init__`](../customer-service/mj/app/services/admin.py#L21) | 复用请求会话创建实时事件服务 |
| [`create_handoff`](../customer-service/mj/app/services/admin.py#L25) | 从会话生成 WAITING 工单，提交由调用方完成 |
| [`get_handoffs`](../customer-service/mj/app/services/admin.py#L35) | 按创建时间列出 WAITING 和 ACTIVE |
| [`get_handoff_messages`](../customer-service/mj/app/services/admin.py#L47) | 按时间列出消息，当前缺工单关联，存在跨会话风险 |
| [`accept_handoff`](../customer-service/mj/app/services/admin.py#L64) | 拒绝已 ACTIVE 的工单，记录客服、切 HUMAN、写接入语并提交 |
| [`_get_handoff_and_conversation`](../customer-service/mj/app/services/admin.py#L90) | 依次对工单和会话加行锁，返回二元组 |
| [`_save_human_reply`](../customer-service/mj/app/services/admin.py#L104) | 创建 HUMAN 消息、刷新活跃时间、添加用户事件 |
| [`reply_messages`](../customer-service/mj/app/services/admin.py#L127) | 保存 payload.text 并提交 |
| [`resolve_reply`](../customer-service/mj/app/services/admin.py#L141) | 设 RESOLVED、切 AI、保存结束提示并提交 |
| [`get_metrics`](../customer-service/mj/app/services/admin.py#L163) | 分别计算会话、工单、排队、人工数 |
| [`_get_count`](../customer-service/mj/app/services/admin.py#L175) | 拼接可选筛选条件，执行 count |

### app/services/auth.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`authorized_user`](../customer-service/mj/app/services/auth.py#L8) | 读取授权头并检查角色 |
| [`decode_access_token`](../customer-service/mj/app/services/auth.py#L40) | 按配置解码 JWT，构造 CurrentUser |
| [`encode_access_token`](../customer-service/mj/app/services/auth.py#L53) | 根据会话用户 ID 签发调用 AI 服务的用户令牌 |

### app/services/chat.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`__init__`](../customer-service/mj/app/services/chat.py#L22) | 注入会话、配置和两项协作服务 |
| [`get_chat_history`](../customer-service/mj/app/services/chat.py#L29) | 按用户读取消息，恢复或创建当前会话并返回模式 |
| [`process_chat`](../customer-service/mj/app/services/chat.py#L68) | 去重、保存输入、按模式分流并提交 |
| [`_get_create_conversation`](../customer-service/mj/app/services/chat.py#L117) | 锁已有会话，检查 AI 超时，需要时创建新会话 |
| [`_create_turn`](../customer-service/mj/app/services/chat.py#L153) | 按会话复用 COLLECTING 或设置新截止时间 |
| [`claim_turn_build_payload`](../customer-service/mj/app/services/chat.py#L181) | 挑选到期任务、锁会话、递增尝试次数、固定快照并提交载荷对应状态 |
| [`_get_latest_user_message_id`](../customer-service/mj/app/services/chat.py#L221) | 查询本会话 USER 最大整数 ID |
| [`_build_request_payload`](../customer-service/mj/app/services/chat.py#L232) | 按上一条非用户消息和快照切分本轮与历史 |
| [`finish_turn`](../customer-service/mj/app/services/chat.py#L293) | 先检查插话，再处理失败重试、人工兜底或成功回复 |
| [`_save_ai_reply`](../customer-service/mj/app/services/chat.py#L367) | 保存完整结果，刷新活跃时间，通知用户及必要的客服端 |

### app/services/realtime.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`__init__`](../customer-service/mj/app/services/realtime.py#L10) | 保留调用方会话 |
| [`add_event`](../customer-service/mj/app/services/realtime.py#L13) | 按通知标记为每个目标写一条事件 |
| [`claim_event`](../customer-service/mj/app/services/realtime.py#L47) | 取最早未发布记录，无记录返回 None |
| [`mark_event`](../customer-service/mj/app/services/realtime.py#L55) | 写入 UTC 发布时间并提交 |

### common/event_loop.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`run_async`](../customer-service/mj/common/event_loop.py#L6) | 使用 Selector 事件循环执行入口协程 |

### common/settings.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`get_settings`](../customer-service/mj/common/settings.py#L40) | 缓存环境配置，改动环境后需重新载入 |

### common/utils.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`get_uid`](../customer-service/mj/common/utils.py#L8) | 生成带前缀的 UUID 字符串 |
| [`get_utcnow`](../customer-service/mj/common/utils.py#L19) | 返回带时区的 UTC 时间 |

### infrastructure/db.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`get_async_session`](../customer-service/mj/infrastructure/db.py#L26) | 向依赖注入提供异步会话，异常时回滚 |
| [`init_db`](../customer-service/mj/infrastructure/db.py#L39) | 先删表再建表，仅限可清空环境 |

### main.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`start_async_uvicorn`](../customer-service/mj/main.py#L14) | 读取地址和端口，启动 Uvicorn 并复用外部事件循环 |

### mock_ai/app.py

| 方法 | 路由 | 职责与调用关系 |
| --- | --- | --- |
| [`start_run`](../customer-service/mj/mock_ai/app.py#L10) | `POST /internal/v1/agent/runs` | 独立模拟接口，仅按最后一条文本决定转人工或普通回复 |

### workers/ai.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`start`](../customer-service/mj/workers/ai.py#L23) | 有任务继续处理，无任务休眠，循环异常指数退避至最多 30 秒 |
| [`_claim_process_turn`](../customer-service/mj/workers/ai.py#L43) | 为本次任务创建会话，串联领取、请求和结算 |
| [`_call_ai_service`](../customer-service/mj/workers/ai.py#L68) | 准备双身份头与超时，POST 后返回结果和异常二元组 |

### workers/realtime.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`__init__`](../customer-service/mj/workers/realtime.py#L23) | 绑定会话工厂与 Redis 客户端 |
| [`start`](../customer-service/mj/workers/realtime.py#L27) | 反复处理未发事件，无可处理事件时等待一秒 |
| [`_claim_process_event`](../customer-service/mj/workers/realtime.py#L36) | 先发布再标记，Redis 错误时不写发布标记 |
| [`main`](../customer-service/mj/workers/realtime.py#L62) | 单独运行实时 Worker 的入口，常规启动已由应用负责 |

## 智能体服务

### agent/agent.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`create_ai_agent`](../ai-service/mj/agent/agent.py#L12) | 注入主模型、备用模型中间件、技能中间件、工具目录、提示词、状态和输出模式 |

### agent/harness/middleware/scope.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`awrap_model_call`](../ai-service/mj/agent/harness/middleware/scope.py#L11) | 按当前技能过滤工具并要求关闭并行工具调用，再把请求交给下一层 |

### agent/harness/rule/action.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`build_page`](../ai-service/mj/agent/harness/rule/action.py#L27) | 将资源 ID 填入后端路径模板，生成按钮字典 |
| [`__init__`](../ai-service/mj/agent/harness/rule/action.py#L39) | 建立动作码到定义的映射 |
| [`get_action_definition`](../ai-service/mj/agent/harness/rule/action.py#L45) | 按动作码查定义 |
| [`get_action_index`](../ai-service/mj/agent/harness/rule/action.py#L48) | 为模型输出描述生成动作与状态索引 |

### agent/harness/rule/skill.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`__init__`](../ai-service/mj/agent/harness/rule/skill.py#L33) | 建立技能码到定义的映射 |
| [`get_skill_definition`](../ai-service/mj/agent/harness/rule/skill.py#L40) | 查找领域指引与工具名单 |
| [`get_skill_index`](../ai-service/mj/agent/harness/rule/skill.py#L43) | 为系统提示生成技能索引 |
| [`get_skill_definitions`](../ai-service/mj/agent/harness/rule/skill.py#L50) | 给 Jev 提供领域候选集合 |

### agent/harness/run/context.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`build_message_context`](../ai-service/mj/agent/harness/run/context.py#L21) | 按技能指导、历史、当前输入的顺序组装模型消息 |
| [`_build_history_messages`](../ai-service/mj/agent/harness/run/context.py#L58) | 依次应用条数、字符数和起始角色规则 |
| [`_format_message`](../ai-service/mj/agent/harness/run/context.py#L96) | 提取文本或序列化对象 |
| [`_build_turn_messages`](../ai-service/mj/agent/harness/run/context.py#L114) | 单条直接使用，多条编号合成一条 |

### agent/harness/run/executor.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`__init__`](../ai-service/mj/agent/harness/run/executor.py#L28) | 绑定请求会话、共享 Agent、设置与校验器 |
| [`run_execute`](../ai-service/mj/agent/harness/run/executor.py#L34) | 先提交 RUNNING，再保存结果、耗时和完成或失败状态 |
| [`_execute_agent`](../ai-service/mj/agent/harness/run/executor.py#L87) | 前检、构建上下文并调用 Agent。校验失败且可重试时，沿用上轮消息和技能码，追加纠错提示后再次推理 |
| [`_summary__tokens`](../ai-service/mj/agent/harness/run/executor.py#L151) | 累计回调中的输入输出用量 |
| [`_update_model_name`](../ai-service/mj/agent/harness/run/executor.py#L159) | 倒序寻找最近 AIMessage 中的模型名 |

### agent/harness/tool/catalog.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`__init__`](../ai-service/mj/agent/harness/tool/catalog.py#L26) | 保存工具集合及名称到分类的映射 |
| [`get_agent_tools`](../ai-service/mj/agent/harness/tool/catalog.py#L33) | 供 Agent 工厂一次注册全部工具 |
| [`get_tool_category`](../ai-service/mj/agent/harness/tool/catalog.py#L40) | 供校验器区分业务与其他记录 |

### agent/harness/tool/definitions.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`search_products`](../ai-service/mj/agent/harness/tool/definitions.py#L19) | 带 query 搜索商品 |
| [`get_product`](../ai-service/mj/agent/harness/tool/definitions.py#L44) | 规范化商品 ID 并读详情 |
| [`list_orders`](../ai-service/mj/agent/harness/tool/definitions.py#L72) | 查询当前用户订单列表，供澄清选项使用 |
| [`get_order`](../ai-service/mj/agent/harness/tool/definitions.py#L91) | 读指定订单，提供页面动作的事实依据 |
| [`get_logistics`](../ai-service/mj/agent/harness/tool/definitions.py#L122) | 按订单查询物流 |
| [`list_after_sales`](../ai-service/mj/agent/harness/tool/definitions.py#L150) | 查询售后列表，可按订单过滤 |
| [`search_knowledge`](../ai-service/mj/agent/harness/tool/definitions.py#L178) | 记录 query，实际调用无参数 search_kb |
| [`load_skill`](../ai-service/mj/agent/harness/tool/definitions.py#L194) | 通过 Command 写技能码和携带工具调用 ID 的 ToolMessage |

### agent/harness/tool/executor.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`execute_tool`](../ai-service/mj/agent/harness/tool/executor.py#L25) | 执行操作并验证响应，异常转失败对象，落库后返回 JSON |
| [`_save_tool_result`](../ai-service/mj/agent/harness/tool/executor.py#L72) | 独立事务保存轨迹关联、调用参数、结果、耗时 |

### agent/harness/validator/action.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`validate_page`](../ai-service/mj/agent/harness/validator/action.py#L13) | 检查动作码与资源，验证后构造跳转入口 |
| [`_validate_get_order`](../ai-service/mj/agent/harness/validator/action.py#L48) | 寻找目标 ID 一致且 success 为真的 get_order 记录 |
| [`_validate_action_order_status`](../ai-service/mj/agent/harness/validator/action.py#L67) | 按动作白名单检查订单状态 |

### agent/harness/validator/answer.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`validate_answer`](../ai-service/mj/agent/harness/validator/answer.py#L37) | 对照工具证据检查资源号、带单位数字和订单状态 |
| [`_collect_evidences`](../ai-service/mj/agent/harness/validator/answer.py#L83) | 汇总工具参数和 data 中的字符串与数值 |
| [`collect_evidence`](../ai-service/mj/agent/harness/validator/answer.py#L94) | 内部递归函数，遍历字典值和列表元素 |

### agent/harness/validator/jev.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`check_input`](../ai-service/mj/agent/harness/validator/jev.py#L14) | 前置判断技能、情绪、转人工意图，并返回 Jev 用量 |
| [`check_output`](../ai-service/mj/agent/harness/validator/jev.py#L73) | 以工具 data 与回复进行语义核验，低于阈值抛校验异常 |

### agent/harness/validator/validator.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`__init__`](../ai-service/mj/agent/harness/validator/validator.py#L21) | 绑定轨迹查询所用会话 |
| [`validate`](../ai-service/mj/agent/harness/validator/validator.py#L24) | 按回复类型分流并按需校验业务证据 |
| [`_build_choices`](../ai-service/mj/agent/harness/validator/validator.py#L99) | 从首个成功的 list_orders 取最多三个订单生成候选 |
| [`build_result`](../ai-service/mj/agent/harness/validator/validator.py#L121) | 按五个统一字段封装业务回复 |

### agent/llm/adapter.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`get_main_llm_model_client`](../ai-service/mj/agent/llm/adapter.py#L11) | 按主模型设置构造 ChatDeepSeek |
| [`get_fallback_llm_model_client`](../ai-service/mj/agent/llm/adapter.py#L23) | 构造 OpenAI 兼容备用模型 |
| [`get_jev_client`](../ai-service/mj/agent/llm/adapter.py#L34) | 构造 TypeSafe 异步客户端 |

### agent/llm/prompt.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`get_system_prompt`](../ai-service/mj/agent/llm/prompt.py#L14) | 融合系统指令与技能目录索引 |

### app/app.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`lifespan`](../ai-service/mj/app/app.py#L12) | 在接收请求前构造 Agent 并保存到 app.state |

### app/dependencies.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`required_user_role`](../ai-service/mj/app/dependencies.py#L15) | 校验 Bearer 用户身份 |
| [`required_damin_role`](../ai-service/mj/app/dependencies.py#L18) | 校验管理员身份，保留源码拼写 |
| [`require_internal_service`](../ai-service/mj/app/dependencies.py#L21) | 核对内部服务请求头，失败抛 403 |
| [`get_executor`](../ai-service/mj/app/dependencies.py#L27) | 组合当前会话与共享 Agent |
| [`get_admin_service`](../ai-service/mj/app/dependencies.py#L30) | 为管理请求注入 AdminService |

### app/routers/admin.py

| 方法 | 路由 | 职责与调用关系 |
| --- | --- | --- |
| [`upload_knowledge_endpoint`](../ai-service/mj/app/routers/admin.py#L10) | `POST /api/v1/knowledge/upload` | 接收 PDF，返回文件名和记录数 |
| [`search_knowledge_endpoint`](../ai-service/mj/app/routers/admin.py#L20) | `GET /api/v1/knowledge` | 列出已存知识记录 |
| [`get_metrics_endpoint`](../ai-service/mj/app/routers/admin.py#L28) | `GET /api/v1/admin/metrics` | 查询 AI 运行统计 |
| [`get_runs_endpoint`](../ai-service/mj/app/routers/admin.py#L35) | `GET /api/v1/runs` | 查最近运行摘要 |
| [`get_run_endpoint`](../ai-service/mj/app/routers/admin.py#L42) | `GET /api/v1/runs/{trace_id}` | 查单条轨迹与工具调用摘要 |

### app/routers/run.py

| 方法 | 路由 | 职责与调用关系 |
| --- | --- | --- |
| [`start_run_endpoint`](../ai-service/mj/app/routers/run.py#L11) | `POST /internal/v1/agent/runs` | 校验 AgentRunPayload，传递用户 access_token 和载荷给 run_execute |

### app/service/admin.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`__init__`](../ai-service/mj/app/service/admin.py#L14) | 保存管理请求的数据库会话 |
| [`get_run`](../ai-service/mj/app/service/admin.py#L17) | 查轨迹及按时间排列的工具记录，返回摘要和结果 |
| [`get_runs`](../ai-service/mj/app/service/admin.py#L48) | 倒序取最近 20 次运行，优先展示回复类型 |
| [`get_metrics`](../ai-service/mj/app/service/admin.py#L73) | 汇总运行数、平均耗时、输入输出量 |
| [`_metric`](../ai-service/mj/app/service/admin.py#L81) | 执行单个聚合表达式 |
| [`search_knowledge`](../ai-service/mj/app/service/admin.py#L84) | 按创建时间列出文件名和文本等 |
| [`upload_knowledge`](../ai-service/mj/app/service/admin.py#L103) | 读 PDF，拼接各页，写一条记录并返回 1 |
| [`search_kb`](../ai-service/mj/app/service/admin.py#L128) | 独立会话读取全部文档，包装为工具响应 |

### app/service/auth.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`get_authorized_user`](../ai-service/mj/app/service/auth.py#L8) | 检查 Bearer 头和角色 |
| [`decode_token`](../ai-service/mj/app/service/auth.py#L23) | 解码后连同原令牌构造用户对象 |

### common/event_loop.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`run_async`](../ai-service/mj/common/event_loop.py#L5) | 使用 Selector 事件循环执行入口协程 |

### common/settings.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`get_settings`](../ai-service/mj/common/settings.py#L62) | 缓存 AI 服务配置 |

### common/utils.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`get_uid`](../ai-service/mj/common/utils.py#L5) | 生成带前缀的 UUID 字符串 |
| [`get_utcnow`](../ai-service/mj/common/utils.py#L14) | 返回带时区的 UTC 时间 |
| [`normalize_resource_id`](../ai-service/mj/common/utils.py#L21) | 清理首尾空格、转大写、横线转下划线 |

### infrastructure/client.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`__init__`](../ai-service/mj/infrastructure/client.py#L10) | 保存用户访问令牌与电商服务设置 |
| [`get_json`](../ai-service/mj/infrastructure/client.py#L14) | 拼接地址，附 Bearer 和可选查询参数，检查状态并解析 JSON |

### infrastructure/db.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`get_async_session`](../ai-service/mj/infrastructure/db.py#L29) | 提供异步会话，异常回滚后重新抛出 |
| [`init_db`](../ai-service/mj/infrastructure/db.py#L40) | 先删表再建表，仅限可清空环境 |

### main.py

| 方法 | 职责与调用关系 |
| --- | --- |
| [`start_async_uvicorn`](../ai-service/mj/main.py#L14) | 读取配置并在当前事件循环运行 AI 服务 |
