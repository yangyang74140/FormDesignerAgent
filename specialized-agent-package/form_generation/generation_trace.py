"""Content-free boundaries for Agent calls; SDK model/repair internals stay opaque."""
from collections.abc import Mapping
from contextvars import ContextVar
from functools import wraps
import asyncio
import json
import logging
import re
from time import perf_counter
from uuid import UUID, uuid4

LOGGER = logging.getLogger("form_agent.generation_trace")
LOGGER.setLevel(logging.INFO)
ACTIVE_TRACE = ContextVar("form_generation_trace", default=None)
MAX_RECORDS = 128
_STATUSES = {"completed", "failed", "waiting", "cancelled", "skipped"}
_REJECTION_CODES = frozenset({
    "INVALID_CASCADER_OPTIONS", "INVALID_CASCADER_FILL", "CASCADER_METADATA_CHANGED", "CASCADER_REPAIR_CHANGED",
    "INVALID_CONVERSION", "FORM_COMPONENT_REQUIRED_CHANGE_MISSING", "FORM_COMPONENT_IR_SLOTS_INVALID",
    "FORM_COMPONENT_IR_STRUCTURE_INVALID", "FORM_COMPONENT_FRAGMENT_MISSING",
    "FORM_COMPONENT_PLAN_PROPERTIES_INVALID", "FORM_CREATION_REFUSAL_CONTRADICTION",
    "native_capability_json_parse_failed", "native_capability_invalid_ir", "native_capability_plan_too_long",
    "native_capability_forbidden_field", "native_capability_not_allowed", "native_capability_slots_schema_failed",
    "native_capability_repair_failed", "native_capability_compiler_failed", "native_capability_output_contract_failed",
})


def _result_fields(result):
    status = result.get("status") if isinstance(result, Mapping) else getattr(result, "status", None)
    error = result.get("error_code") if isinstance(result, Mapping) else getattr(result, "error_code", None)
    fields = {"resultStatus": status if isinstance(status, str) and status in _STATUSES else "unknown"}
    if error == "form_requirement_scope_mismatch":
        fields["reason"] = "requirement_scope_mismatch"
    return fields


class _Trace:
    def __init__(self, step, context):
        self.step = step
        self.trace_id = str(uuid4())
        self.run_id = None
        run_id = getattr(context, "run_id", None)
        if isinstance(run_id, (str, UUID)):
            try:
                self.run_id = str(UUID(str(run_id)))
            except ValueError:
                pass
        self.started = perf_counter()
        self.native_calls = 0
        self.compiler_calls = 0
        self.sequence = 0
        self.dropped = 0
        self.records = []

    def emit(self, stage, phase, *, terminal=False, **fields):
        if len(self.records) >= MAX_RECORDS - (0 if terminal else 1):
            self.dropped += 1
            return
        self.sequence += 1
        record = {"code": "FORM_GENERATION_TRACE", "traceId": self.trace_id, "step": self.step,
                  "sequence": self.sequence, "stage": stage, "phase": phase,
                  "elapsedMs": round((perf_counter() - self.started) * 1000, 3), **fields}
        if self.run_id is not None:
            record["runId"] = self.run_id
        self.records.append(record)
        try:
            LOGGER.info("FORM_GENERATION_TRACE %s", json.dumps(record, separators=(",", ":")))
        except Exception:
            # A failing log sink must not mask a business result or cancellation.
            pass

    def finish(self, phase, **fields):
        self.emit("step", phase, terminal=True, nativeCalls=self.native_calls,
                  compilerCalls=self.compiler_calls, droppedRecords=self.dropped, **fields)


def traced_step(step):
    def decorate(handler):
        @wraps(handler)
        async def traced(context, *args, **kwargs):
            if ACTIVE_TRACE.get() is not None:
                return await handler(context, *args, **kwargs)
            trace = _Trace(step, context)
            token = ACTIVE_TRACE.set(trace)
            trace.emit("step", "started")
            try:
                result = await handler(context, *args, **kwargs)
                fields = _result_fields(result)
                trace.finish("completed" if fields["resultStatus"] == "completed" else "returned", **fields)
                if isinstance(result, Mapping):
                    diagnostics = result.get("diagnostics")
                    result = {**result, "diagnostics": [
                        *(diagnostics if isinstance(diagnostics, list) else []), *trace.records]}
                    output = result.get("output")
                    if isinstance(output, Mapping) and "diagnostics" in output:
                        output_diagnostics = output["diagnostics"]
                        result["output"] = {**output, "diagnostics": [
                            *(output_diagnostics if isinstance(output_diagnostics, list) else []), *trace.records]}
                return result
            except asyncio.CancelledError:
                trace.finish("cancelled")
                raise
            except Exception:
                trace.finish("failed")
                raise
            finally:
                ACTIVE_TRACE.reset(token)
        return traced
    return decorate


def _request_fields(kwargs, profile):
    fields = {"generationProfile": profile} if profile in {"existing_properties", "general"} else {}
    try:
        serialized = json.dumps({key: value for key, value in kwargs.items() if key != "compiler"},
                                ensure_ascii=False, separators=(",", ":"))
        fields["requestBytes"] = len(serialized.encode("utf-8"))
    except (TypeError, ValueError, RecursionError, UnicodeError):
        pass
    return fields


def _schema_keys(schema, depth=0):
    if depth > 64 or not isinstance(schema, Mapping):
        return set()
    keys = set()
    for bucket in ("properties", "$defs", "definitions"):
        members = schema.get(bucket)
        if isinstance(members, Mapping):
            if bucket == "properties":
                keys.update(key for key in members if isinstance(key, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key))
            for child in members.values():
                keys.update(_schema_keys(child, depth + 1))
    keys.update(_schema_keys(schema.get("items"), depth + 1))
    for bucket in ("anyOf", "oneOf", "allOf"):
        branches = schema.get(bucket)
        if isinstance(branches, list):
            for child in branches:
                keys.update(_schema_keys(child, depth + 1))
    return keys


def _diagnostic_path(path, keys):
    if not isinstance(path, str) or len(path) > 512 or not path.startswith("$"):
        return "$"
    safe = "$"
    for segment in path.split(".")[1:]:
        match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)(?:\[[0-9]{1,6}\])*", segment)
        if not match or match[1] not in keys:
            break
        safe += "." + segment
    return safe


def _trace_rejections(trace, result, menu, *, boundary, ir=None, **fields):
    diagnostics = result.get("diagnostics") if isinstance(result, Mapping) else getattr(result, "diagnostics", None)
    if not isinstance(diagnostics, list):
        return
    schemas = {entry["capability"]: entry.get("slots_schema", {}) for entry in menu
               if isinstance(entry, Mapping) and isinstance(entry.get("capability"), str)}
    # These are protocol names, not a license to accept them in IR or business values.
    keys = {"plan_items", "capability", "slots", "children", "options", "id", "name", "action", "arguments", "page_schema_json"}
    for schema in schemas.values():
        keys.update(_schema_keys(schema))
    entries = ir.get("plan_items") if isinstance(ir, Mapping) else None
    if entries is None and isinstance(ir, Mapping) and "capability" in ir:
        entries = [ir]
    for diagnostic in diagnostics[:MAX_RECORDS]:
        if not isinstance(diagnostic, Mapping):
            continue
        code = diagnostic.get("code")
        if not isinstance(code, str) or code not in _REJECTION_CODES:
            continue
        capability = diagnostic.get("capability")
        capability = capability if isinstance(capability, str) else None
        path = _diagnostic_path(diagnostic.get("path"), keys)
        index = re.match(r"\$\.plan_items\[([0-9]{1,6})\](?:\.|$)", path)
        if capability not in schemas and isinstance(entries, list) and (index or len(entries) == 1):
            position = int(index[1]) if index else 0
            entry = entries[position] if position < len(entries) else None
            capability = entry.get("capability") if isinstance(entry, Mapping) else None
            capability = capability if isinstance(capability, str) else None
        structure = {}
        if "actual" in diagnostic:
            structure["actualType"] = {dict: "object", list: "array", str: "string", bool: "boolean",
                int: "number", float: "number", type(None): "null"}.get(type(diagnostic["actual"]), "unknown")
        expected = diagnostic.get("expected", diagnostic.get("allowedSlots"))
        vocabulary = keys | set(schemas) | {"object", "array", "string", "boolean", "number", "integer", "null"}
        if isinstance(expected, str) and expected in vocabulary:
            structure["expected"] = expected
        elif (isinstance(expected, list) and len(expected) <= 64
                and all(isinstance(value, str) and value in vocabulary for value in expected)):
            structure["expected"] = list(expected)
        trace.emit("validation", "rejected", validationStage=boundary, diagnosticCode=code,
                   path=path, **({"capability": capability} if capability in schemas else {}), **structure, **fields)


async def traced_generate(step_context, *, purpose, request_profile=None, **kwargs):
    trace = ACTIVE_TRACE.get()
    if trace is None:
        return await step_context.native_capability.generate(**kwargs)
    trace.native_calls += 1
    call = trace.native_calls
    compiler = kwargs["compiler"]
    menu = kwargs.get("allowed_capabilities", [])

    def traced_compiler(ir_payload, context):
        trace.compiler_calls += 1
        callback = trace.compiler_calls
        started = perf_counter()
        trace.emit("compiler", "started", purpose=purpose, call=call, callback=callback)
        try:
            result = compiler(ir_payload, context)
        except asyncio.CancelledError:
            trace.emit("compiler", "cancelled", purpose=purpose, call=call, callback=callback,
                       durationMs=round((perf_counter() - started) * 1000, 3))
            raise
        except Exception:
            trace.emit("compiler", "failed", purpose=purpose, call=call, callback=callback,
                       durationMs=round((perf_counter() - started) * 1000, 3))
            raise
        fields = _result_fields(result)
        if fields["resultStatus"] == "failed":
            _trace_rejections(trace, result, menu, boundary="plugin_compiler", ir=ir_payload,
                              purpose=purpose, call=call, callback=callback)
        trace.emit("compiler", "completed" if fields["resultStatus"] == "completed" else "returned",
                   purpose=purpose, call=call, callback=callback,
                   durationMs=round((perf_counter() - started) * 1000, 3), **fields)
        return result

    kwargs["compiler"] = traced_compiler
    started = perf_counter()
    trace.emit("native_generate", "started", purpose=purpose, call=call, sdkRepairVisibility="opaque",
               **_request_fields(kwargs, request_profile))
    try:
        result = await step_context.native_capability.generate(**kwargs)
    except asyncio.CancelledError:
        trace.emit("native_generate", "cancelled", purpose=purpose, call=call,
                   durationMs=round((perf_counter() - started) * 1000, 3))
        raise
    except Exception:
        trace.emit("native_generate", "failed", purpose=purpose, call=call,
                   durationMs=round((perf_counter() - started) * 1000, 3))
        raise
    fields = _result_fields(result)
    diagnostics = result.get("diagnostics") if isinstance(result, Mapping) else getattr(result, "diagnostics", None)
    native_diagnostics = [entry for entry in diagnostics if isinstance(entry, Mapping)
        and isinstance(entry.get("code"), str) and entry["code"].startswith("native_capability_")
    ] if isinstance(diagnostics, list) else []
    _trace_rejections(trace, {"diagnostics": native_diagnostics}, menu, boundary="native_return",
                      purpose=purpose, call=call)
    trace.emit("native_generate", "completed" if fields["resultStatus"] == "completed" else "returned",
               purpose=purpose, call=call, durationMs=round((perf_counter() - started) * 1000, 3), **fields)
    return result
