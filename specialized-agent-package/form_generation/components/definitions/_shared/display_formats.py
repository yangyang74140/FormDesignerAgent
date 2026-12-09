"""Declarative value shapes; only the Agent owns property-specific display wording."""
from __future__ import annotations

from typing import Any


def modeled_default(value_type: str, system_mode: tuple[str, str] | None = None) -> dict[str, Any]:
    modes = [{"value": "undefined", "label": "无"}, {"value": "custom", "label": "自定义"}]
    if system_mode:
        modes.append({"value": system_mode[0], "label": system_mode[1]})
    return {"kind": "modeled-default", "valueType": value_type, "modes": modes}


def text_length() -> dict[str, Any]:
    return {"kind": "text-length", "labels": {"enabled": "开启", "disabled": "关闭", "limit": "长度上限"}}


def format_validation(options: tuple[tuple[str, str], ...]) -> dict[str, Any]:
    return {"kind": "format-validation", "noneValue": "none",
            "options": [{"value": value, "label": label} for value, label in options],
            "labels": {"message": "提示内容", "inactive": "不生效"}}


def numeric_range() -> dict[str, Any]:
    return {"kind": "numeric-range", "labels": {
        "min": "最小值", "max": "最大值", "message": "提示内容", "inclusive": "含", "disabled": "关闭",
    }}


def selection_limit() -> dict[str, Any]:
    return {"kind": "selection-limit", "labels": {
        "enabledField": "是否开启", "count": "最多选择数量", "message": "提示内容",
        "enabled": "开启", "disabled": "关闭",
    }}


def temporal_bound(value_type: str) -> dict[str, Any]:
    descriptor = {"kind": "temporal-bound", "valueType": value_type, "labels": {
        "disabled": "关闭", "fixed": "固定值", "field": "字段值", "dynamic": "动态值", "current": "填写时",
    }}
    if value_type == "date":
        descriptor["labels"].update(before="填写前", after="填写后")
        descriptor["anchors"] = [{"value": value, "label": label} for value, label in (
            ("today", "当天"), ("currentWeek", "当周"), ("currentMonth", "当月"),
            ("nextMonth", "下月"), ("currentQuarter", "当季"), ("currentYear", "当年"),
        )]
        descriptor["units"] = [{"value": value, "label": label} for value, label in (
            ("day", "天"), ("week", "周"), ("month", "月"), ("quarter", "季"), ("year", "年"),
        )]
    return descriptor


def weekdays() -> dict[str, Any]:
    return {"kind": "weekdays", "labels": {"enabled": "开启", "disabled": "关闭"},
            "options": [{"value": value, "label": label} for value, label in (
                ("1", "周一"), ("2", "周二"), ("3", "周三"), ("4", "周四"),
                ("5", "周五"), ("6", "周六"), ("0", "周日"),
            )]}


def choice_options() -> dict[str, Any]:
    return {"kind": "choice-options", "labels": {
        "item": "选项", "items": "选项列表", "isColor": "颜色", "nextValueSeed": "下一个选项值序号",
        "enabled": "开启", "disabled": "关闭",
    }, "fields": [
        {"key": key, "label": label, "valueType": value_type}
        for key, label, value_type in (
            ("primaryKey", "选项标识", "string"), ("value", "选项值", "string"),
            ("label", "选项文字", "string"), ("activeKey", "默认选中", "boolean"),
            ("disabled", "禁用", "boolean"), ("color", "颜色", "nullable-string"),
            ("associateDirectory", "关联知识库目录", "string"),
        )
    ]}


def choice_default(*, multiple: bool) -> dict[str, Any]:
    return {"kind": "choice-default", "multiple": multiple}


def tree_options() -> dict[str, Any]:
    return {"kind": "tree-options", "labels": {"empty": "无", "disabled": "禁用"}}


def tree_default() -> dict[str, Any]:
    return {"kind": "tree-default", "labels": {"empty": "无"}}
