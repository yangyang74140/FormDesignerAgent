"""Resolve the paired designer's static capabilities and explicit runtime restrictions."""
from copy import deepcopy
from typing import Any, Mapping

from .modes import CapabilityUnavailable, resolve_modes

CONTEXT_VERSION = "form_context.v2"


class ResolvedCapabilities(dict):
    """Private in-process snapshot; never an accepted network representation."""

    def __init__(self, value=(), *, diagnostic=None):
        super().__init__(value)
        self.diagnostic = diagnostic


def _reject(message: str) -> None:
    raise CapabilityUnavailable("INVALID_CAPABILITY_RESTRICTION", message)


def _same_static_value(expected: Any, value: Any) -> bool:
    if isinstance(expected, Mapping):
        return (isinstance(value, Mapping) and expected.keys() == value.keys()
                and all(_same_static_value(item, value[key]) for key, item in expected.items()))
    if isinstance(expected, list):
        return (isinstance(value, list) and len(expected) == len(value)
                and all(_same_static_value(left, right) for left, right in zip(expected, value)))
    return type(value) is type(expected) and value == expected


def narrow_capabilities(baseline: Mapping[str, Any], restrictions: Any) -> dict[str, Any]:
    """Only remove existing rights; unknown fields and wider values fail closed."""
    if not isinstance(restrictions, Mapping):
        _reject("本轮能力限制必须为对象。")

    def narrow(original, change, path):
        if isinstance(original, Mapping):
            if not isinstance(change, Mapping):
                _reject("本轮能力限制不能替换能力结构。")
            result = deepcopy(dict(original))
            for key, value in change.items():
                if key not in original:
                    _reject("本轮能力限制引用了未登记的能力字段。")
                child_path = (*path, key)
                if value is None:
                    removable = (
                        len(child_path) == 3 and child_path[:2] == ("capabilities", "components")
                        or len(child_path) == 4 and child_path[:2] == ("capabilities", "components") and key in {"create", "writableProps"}
                        or len(child_path) == 5 and child_path[:2] == ("capabilities", "components") and path[-1] == "properties"
                        or len(child_path) == 4 and child_path[:3] == ("capabilities", "formConfig", "properties")
                        or len(child_path) == 2 and path == ("supportedActionVersions",)
                    )
                    if not removable:
                        _reject("此能力字段不能删除；删除校验范围可能扩大权限。")
                    del result[key]
                elif (child_path in {("capabilities", "fieldNameRules"), ("capabilities", "optionRules"), ("capabilities", "unsupportedIntents")}
                      or child_path[:2] == ("capabilities", "formConfig") and (
                          child_path == ("capabilities", "formConfig", "rules")
                          or len(child_path) == 5 and child_path[2] == "properties"
                          and key in {"valueSchema", "storageKeys", "handlerId", "label", "defaultValue"})):
                    if not _same_static_value(original[key], value):
                        _reject("不能以收窄覆盖命名约束或不支持清单。")
                else:
                    result[key] = narrow(original[key], value, child_path)
            return result
        if isinstance(original, list):
            if (not isinstance(change, list) or any(type(item) is not str for item in change)
                    or len(set(change)) != len(change) or not set(change) <= set(original)):
                _reject("本轮能力列表只能缩小包内已登记范围。")
            return deepcopy(change)
        if type(original) is bool:
            if type(change) is not bool or change and not original:
                _reject("本轮能力开关不能扩大包内能力。")
            return change
        if type(change) is not type(original) or change != original:
            _reject("本轮能力限制不能改写静态执行约定。")
        return deepcopy(original)

    return narrow(baseline, restrictions, ())


def resolve_profile(value: Any, context: Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(value, ResolvedCapabilities):
        return {"capabilities": deepcopy(value)}
    if not value:
        return {"capabilities": {}}
    if not isinstance(value, Mapping) or value.get("contextVersion") != CONTEXT_VERSION:
        raise CapabilityUnavailable("CONTEXT_CONTRACT_UNSUPPORTED", "宿主必须使用form_context.v2，不再传全量组件能力清单。")
    if set(value) - {"contextVersion", "profileRef", "restrictions"}:
        raise CapabilityUnavailable("CONTEXT_CONTRACT_UNSUPPORTED", "请求只接受能力版本引用及本轮收窄，不接受静态能力清单。")
    from .components.definitions._shared.capability_profiles import PROFILE_REF, CAPABILITY_PROFILES
    if any(key in context for key in ("supportedActionVersions", "supportedProposalVersions", "fieldNameRules", "optionRules",
                                       "components", "propertyRules", "handlers", "propertyCatalog")):
        raise CapabilityUnavailable("CONTEXT_CONTRACT_UNSUPPORTED", "静态能力、动作版本和命名规则必须来自能力profile，不允许请求覆盖。")
    if value.get("profileRef") != PROFILE_REF:
        raise CapabilityUnavailable("CAPABILITY_PROFILE_MISMATCH", "设计器能力版本未登记或不一致，请同步Agent与设计器。")
    if context.get("snapshotScope") != "full":
        raise CapabilityUnavailable("FULL_SNAPSHOT_REQUIRED", "每轮请求必须提供完整最新画布快照，不能只传选中字段或旧快照。")
    schema = context.get("currentSchema")
    if not isinstance(schema, Mapping) or not isinstance(schema.get("fields"), list):
        raise CapabilityUnavailable("FULL_SNAPSHOT_REQUIRED", "完整画布快照必须含真实fields列表；空白画布请显式提供空列表。")
    device, layout = resolve_modes(context)
    baseline = CAPABILITY_PROFILES.get(f"{device}/{layout}")
    if baseline is None:
        raise CapabilityUnavailable("CAPABILITY_PROFILE_MISMATCH", "此端布局未登记设计器能力。")
    profile = narrow_capabilities(baseline, value.get("restrictions", {}))
    if not isinstance(profile.get("capabilities"), Mapping):
        _reject("不能删除完整能力结构，请用具体动作或组件收窄。")
    profile["capabilities"] = ResolvedCapabilities(profile["capabilities"])
    return profile
