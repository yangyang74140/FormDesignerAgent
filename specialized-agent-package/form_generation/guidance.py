"""Shared scene choices, snapshot fingerprints and cancellation helpers."""

from collections.abc import Mapping
from copy import deepcopy
import hashlib
import json

def is_empty_canvas(context):
    schema, canvas = context.get("currentSchema", {}), context.get("canvas", {})
    return (isinstance(schema, Mapping) and schema.get("fields") == []
            and isinstance(canvas, Mapping) and canvas.get("isBlank") is True)


def form_creation_fingerprint(context):
    return hashlib.sha256(json.dumps(context, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def scenario_options(value):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("场景引导必须提供三个具体推荐项，其他入口由编译器添加")
    options = []
    labels = set()
    for index, item in enumerate(value, 1):
        if not isinstance(item, Mapping) or set(item) != {"label", "description"}:
            raise ValueError("场景推荐项只允许 label 和 description")
        label, description = item["label"], item["description"]
        if not isinstance(label, str) or not label.strip() or not isinstance(description, str) or not description.strip():
            raise ValueError("场景推荐标题与说明必须为非空文本")
        label = label.strip()
        if label in labels or "其他" in label:
            raise ValueError("场景推荐项不得重复或占用其他入口")
        labels.add(label)
        options.append({"id": f"scenario-{index}", "label": label, "description": description.strip()})
    return options + [{"id": "other", "label": "其他", "description": "补充你需要的具体场景或用途。"}]


def _value(answer, key):
    return answer.get(key) if isinstance(answer, Mapping) else getattr(answer, key, None)


def _cancelled(data):
    result = deepcopy(data)
    proposal = result["proposal"]
    for key in ("question", "choices", "clarificationOptions", "fieldClarification"):
        proposal.pop(key, None)
    result.pop("answer", None)
    proposal.update(status="no_change", summary="已取消本次引导，未生成或应用变更。", diagnostics=[])
    return {"status": "completed", "output": result}
