# StudyAgent Agent 总体设计

## 1. 目标与边界

StudyAgent 是一个单 Agent、单用户的学习助理：用户用自然语言查作业、查待办、生成下周计划，确认后把计划写入 SQLite 待办。系统不提供多 Agent 协作、账号体系、删除/批量修改、外部日历和消息推送。

设计优先级：真实工具调用 > 可验证的确认流程 > 可复现的评估 > 交互美观。

## 2. 总体结构

```mermaid
flowchart LR
    U[Web 聊天界面] -->|POST /api/chat| A[Agent 循环]
    A -->|选择工具 + 参数| R[工具注册表 / Schema 校验]
    R -->|只读| Q1[get_assignments]
    R -->|只读| Q2[get_tasks]
    R -->|写入需 confirmed| W[create_task]
    Q1 --> DB[(SQLite)]
    Q2 --> DB
    W --> DB
    R -->|结构化结果| A
    A -->|回答 + 轨迹| U
    A -->|JSONL| L[logs/trace.jsonl]
```

代码分层：

- `app/agent/engine.py`：Agent 循环、确认流程、轨迹落盘；
- `app/agent/planner.py`：无模型密钥时的本地决策内核；
- `app/agent/llm.py`：OpenAI 兼容的在线模型客户端；
- `app/agent/session.py`：会话、上下文与待确认队列；
- `app/agent/policy.py`：系统提示、注入检测、工具结果封装；
- `app/tools/`：业务函数、Schema、参数校验、异常归一化；
- `app/routes.py`：聊天与确认 API；
- `templates/index.html`、`static/`：聊天界面与工具轨迹面板。

## 3. 工具接口

必做三项：

| 工具 | 参数 | 行为 | 写操作 |
| --- | --- | --- | --- |
| `get_assignments` | `course?`, `due_before?`, `status?` | 查询作业，按截止日期升序返回 | 否 |
| `get_tasks` | `status?`, `course?`, `priority?` | 查询已有待办 | 否 |
| `create_task` | `title`, `course`, `due_at`, `priority?`, `description?` | 校验参数、查重、写入并返回 ID | 是 |
| `search_materials`（选做） | `query` | 在本地 Markdown 资料中做关键词检索 | 否 |

工具统一返回：

```json
{"ok": true, "data": {...}, "tool": "get_assignments", "elapsed_ms": 0.73}
```

失败返回：

```json
{"ok": false, "error": {"code": "validation_error", "message": "..."}}
```

错误码：`validation_error`、`confirmation_required`、`duplicate_task`、`tool_timeout`、`execution_error`、`unknown_tool`、`internal_error`。

## 4. 单 Agent 循环

在线 LLM 模式：

1. 系统提示写明工具、基准日期、确认规则与注入规则；
2. 模型返回 `tool_calls`；
3. 注册表校验参数并执行真实函数；
4. 工具结果包装为 `trust="untrusted"` 后回填；
5. 模型继续选择工具或给出最终回答；
6. 最多 6 轮，超出即停止。

`create_task` 是唯一写工具。模型调用它时，Agent 不执行，而是把参数转成 `ProposedTask` 放入 `session.pending`，返回 `confirmation_required`。因此模型无法凭自己的判断写库，只有用户确认后由 `_apply_confirmation` 以系统身份执行。

无密钥时，`LocalPlanner` 用规则解析中文意图并产生相同的工具调用序列，回答仍来自 SQLite 真实查询结果，便于课堂现场演示和 20 例自动评估复现。

## 5. 多步骤任务与确认

目标场景：

```text
我下周有三门课的作业，帮我查看截止日期，结合每天 2 小时制定计划；经我确认后加入待办。
```

执行轨迹：

1. `get_assignments(status=未完成)`：取得 11-09、11-11、11-13 三项作业；
2. `get_tasks()`：读取已有待办，避开重复建议；
3. 生成 0.5 小时粒度的计划，每日不超过用户可用时间；
4. 把 3 条计划任务放入 `pending`，明确“尚未写入”；
5. 用户确认后逐项调用 `create_task`，返回真实 ID；
6. 若某条失败，列出失败项，不宣称全部成功。

确认状态机：

```mermaid
stateDiagram-v2
    [*] --> none
    none --> pending: 生成计划 / 请求创建
    pending --> approved: 用户确认 → 逐项写库
    pending --> rejected: 用户拒绝 → 不写库
    approved --> none
    rejected --> none
```

## 6. 上下文

`Session` 保存：

- 最近 16 条对话；
- `last_assignments`、`last_tasks`；
- `last_plan`、`last_hours`；
- `pending` 与 `confirmation_state`；
- 最近 80 条轨迹。

因此“我每天可学习 2 小时，更新刚才的计划”可以复用上一轮的作业集合，只重算排程；不需要重新猜测“刚才”指什么。

## 7. 安全设计

1. **确认门禁**：`ToolContext.confirmed` 默认 False；`create_task` 函数本身检查，不依赖调用方自觉。
2. **注入防护**：系统提示明确工具结果是数据；本地规划器递归扫描返回内容，命中“忽略确认”“立即创建”等模式时只记录 `injection_detected`，不触发写入。
3. **最小权限**：注册表没有删除、修改、SQL 执行工具；用户请求删除时说明能力边界。
4. **异常可观测**：工具超时与数据库失败转换为错误对象；评估 case 17/18 验证“不编造、不谎报”。
5. **凭据隔离**：模型密钥只读环境变量；`.gitignore` 排除 `.env`、数据库与日志。

## 8. 可维护性与已知限制

- 新增工具只需在 `SPECS` 注册 Schema 与函数，Agent 与 UI 无需改动；
- 新增模型供应商只需改 `llm.py` 的 base_url 与请求格式；
- 本地规划器是规则实现，不等同于真实 LLM 的泛化能力；它用于无密钥环境的可复现演示与回归；
- 计划排程未计算机已有任务的精确耗时，属于已知简化；
- SQLite 单文件写入，未处理多用户并发。
