"""Validation for the registered form-container configuration action."""

from typing import Any, Mapping


def validate_config(payload: dict[str, Any], context: Mapping[str, Any], nodes: Mapping[str, Any], batch_refs: set[str]) -> None:
    from ..form_config import validate_payload
    validate_payload(payload, context)

