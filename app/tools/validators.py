"""轻量 JSON Schema 校验器。

只覆盖本项目工具 Schema 用到的关键字，避免引入额外依赖。
"""
from __future__ import annotations

from typing import Any

from .base import ValidationError

_TYPE_MAP = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "object": dict,
    "array": list,
}


def validate(instance: Any, schema: dict, *, path: str = "arguments") -> None:
    expected = schema.get("type")
    if expected:
        py_type = _TYPE_MAP[expected]
        # bool 是 int 的子类，需要单独排除
        if expected in ("integer", "number") and isinstance(instance, bool):
            raise ValidationError(f"{path} 类型应为 {expected}")
        if not isinstance(instance, py_type):
            raise ValidationError(f"{path} 类型应为 {expected}")

    if expected == "string":
        if "minLength" in schema and len(instance.strip()) < schema["minLength"]:
            raise ValidationError(f"{path} 长度不能少于 {schema['minLength']} 个字符")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            raise ValidationError(f"{path} 长度不能超过 {schema['maxLength']} 个字符")
        if "pattern" in schema:
            import re

            if not re.fullmatch(schema["pattern"], instance):
                raise ValidationError(f"{path} 格式不符合要求")

    if "enum" in schema and instance not in schema["enum"]:
        raise ValidationError(f"{path} 取值必须是 {schema['enum']} 之一")

    if expected == "object":
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in instance:
                raise ValidationError(f"缺少必填参数 {key}")
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in props:
                    raise ValidationError(f"不支持参数 {key}")
        for key, value in instance.items():
            if key in props:
                validate(value, props[key], path=f"{path}.{key}")
