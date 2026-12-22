"""Negotiation for the required PC writable confirmation contracts."""
from collections.abc import Mapping

from .modes import CapabilityUnavailable

CHANGE_CONTRACT = "form_change_proposal.v1"
CHANGE_VERSION = "form_change_actions.v1"
CREATE_KIND = "shared.form-create-confirm"
CHANGE_KIND = "shared.form-change-confirm"


def declared(value, name):
    if isinstance(value, str):
        return value == name
    if isinstance(value, (list, tuple)):
        return name in value
    if isinstance(value, Mapping):
        if "versions" in value or "schemaVersions" in value:
            return declared(value.get("versions", value.get("schemaVersions")), name)
        return value.get(name) is True
    return False


def change_enabled(context):
    caps = context.get("capabilities", {})
    return isinstance(caps, Mapping) and ("propertyEditing" not in caps or declared(context.get("supportedProposalVersions"), CHANGE_CONTRACT)) and all((
        declared(caps.get("supportedProposalContracts"), CHANGE_CONTRACT),
        declared(caps.get("supportedPresentationKinds"), CHANGE_KIND),
        declared(caps.get("supportedActionVersions", context.get("supportedActionVersions")), CHANGE_VERSION),
    ))


def change_confirmation_kind(context, intent):
    """Whole-form presentation does not replace incremental execution authorization."""
    if not change_enabled(context):
        raise CapabilityUnavailable("CHANGE_CONTRACT_UNSUPPORTED", "宿主未声明统一变更协议、展示组件及动作版本。")
    if intent != "form_creation":
        return CHANGE_KIND
    if not declared(context["capabilities"].get("supportedPresentationKinds"), CREATE_KIND):
        raise CapabilityUnavailable("CREATE_CONTRACT_UNSUPPORTED", "宿主未声明新建表单确认组件。")
    return CREATE_KIND
