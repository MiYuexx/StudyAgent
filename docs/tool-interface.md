# 工具接口说明

Agent 只通过注册表调用工具。所有参数先经 JSON Schema 校验，再进入业务函数；所有异常统一转换为 `{ok:false, error}`。

## 1. get_assignments

查询课程作业与截止日期。

JSON Schema：

```json
{
  "type": "object",
  "properties": {
    "course": {"type": "string", "description": "课程名，支持模糊匹配"},
    "due_before": {"type": "string", "pattern": "^\\d{4}-\\d{2}-\\d{2}$", "description": "截止日期上界，含当天"},
    "status": {"type": "string", "enum": ["未完成", "已提交"]}
  },
  "additionalProperties": false
}
```

成功示例：

```json
{
  "ok": true,
  "data": {
    "count": 1,
    "assignments": [
      {"id": 1, "course": "数据结构", "title": "链表实验报告", "due_at": "2026-11-09", "status": "未完成", "description": "..."}
    ]
  },
  "tool": "get_assignments",
  "elapsed_ms": 0.73
}
```

行为：按 `due_at` 升序返回；`due_before` 必须是有效日期；查不到返回 `count=0`，不编造。

## 2. get_tasks

读取已有待办。

JSON Schema：

```json
{
  "type": "object",
  "properties": {
    "status": {"type": "string", "enum": ["待完成", "进行中", "已完成"]},
    "course": {"type": "string"},
    "priority": {"type": "string", "enum": ["高", "中", "低"]}
  },
  "additionalProperties": false
}
```

成功示例：

```json
{
  "ok": true,
  "data": {
    "count": 2,
    "tasks": [
      {"id": 1, "title": "高数第三章习题", "course": "高等数学", "due_at": "2026-11-08", "priority": "高", "status": "待完成"}
    ]
  }
}
```

## 3. create_task（写操作）

写入一条待办。

JSON Schema：

```json
{
  "type": "object",
  "properties": {
    "title": {"type": "string", "minLength": 1, "maxLength": 100},
    "course": {"type": "string", "minLength": 1, "maxLength": 60},
    "due_at": {"type": "string", "pattern": "^\\d{4}-\\d{2}-\\d{2}$"},
    "priority": {"type": "string", "enum": ["高", "中", "低"]},
    "description": {"type": "string", "maxLength": 1000}
  },
  "required": ["title", "course", "due_at"],
  "additionalProperties": false
}
```

确认规则：

- 工具函数内部检查 `ctx.confirmed`；未确认时抛出 `ConfirmationRequired`，返回 `confirmation_required` 和 `staged` 参数；
- `ctx.confirmed=True` 只能由 `Agent._apply_confirmation` 在用户确认后注入；
- 相同 `title + course + due_at` 已存在时返回 `duplicate_task`，不重复插入。

成功示例：

```json
{"ok": true, "data": {"created": true, "task_id": 8, "title": "完成数据结构：链表实验报告", "status": "待完成"}}
```

未确认示例：

```json
{
  "ok": false,
  "error": {"code": "confirmation_required", "message": "写入操作尚未获得用户确认"},
  "staged": {"title": "完成数据结构：链表实验报告", "course": "数据结构", "due_at": "2026-11-09", "priority": "高"}
}
```

## 4. search_materials（选做）

```json
{
  "type": "object",
  "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 80}},
  "required": ["query"],
  "additionalProperties": false
}
```

在 `docs/materials/*.md` 中按关键词扫描，返回 `{file, line, snippet}`，回答须注明文件名。

## 5. 错误码

| 错误码 | 触发条件 | Agent 行为 |
| --- | --- | --- |
| `validation_error` | 参数缺失、类型错误、日期非法、长度超限 | 说明具体字段，不写库 |
| `confirmation_required` | 未确认调用 `create_task` | 转为待确认清单，请用户确认 |
| `duplicate_task` | 同标题、同课程、同截止日期已存在 | 返回已有 ID，提示不重复创建 |
| `tool_timeout` | 工具超时（测试注入） | 明说超时，不返回虚构数据 |
| `execution_error` | 数据库写入失败 | 明说失败，不宣称成功 |
| `unknown_tool` | 未注册工具名 | 说明能力边界 |
| `internal_error` | 其他未预期异常 | 记录日志并返回错误 |

## 6. 调用轨迹

每次调用写入 `logs/trace.jsonl`，字段包括：

```json
{"ts":"2026-12-03T16:02:34","session":"s-...","engine":"local","event":"tool_call","tool":"get_assignments","arguments":{"status":"未完成"}}
{"ts":"2026-12-03T16:02:34","session":"s-...","engine":"local","event":"tool_result","tool":"get_assignments","ok":true,"result":{...}}
```

Web 界面的“工具轨迹”面板直接消费同一份事件，展示工具名、参数、成功/失败、耗时与结果摘要。
