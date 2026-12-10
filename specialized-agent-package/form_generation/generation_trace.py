"""Content-free boundaries for Agent calls; SDK model/repair internals stay opaque."""
from collections.abc import Mapping
from contextvars import ContextVar
from functools import wraps
import asyncio
import json
import logging
from time import perf_counter
from uuid import UUID, uuid4

LOGGER = logging.getLogger("form_agent.generation_trace")
LOGGER.setLevel(logging.INFO)
ACTIVE_TRACE = ContextVar("form_generation_trace", default=None)
MAX_RECORDS = 128
_STATUSES = {"completed", "failed", "waiting", "cancelled", "skipped"}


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


def trace_retry(reason):
    if reason not in {"knowledge_scope_mismatch", "field_guidance_structure_missing"}:
        return
    trace = ACTIVE_TRACE.get()
    if trace is not None:
        trace.emit("retry", "started", reason=reason)


def _request_fields(kwargs, profile):
    fields = {"generationProfile": profile} if profile in {"existing_properties", "general"} else {}
    try:
        serialized = json.dumps({key: value for key, value in kwargs.items() if key != "compiler"},
                                ensure_ascii=False, separators=(",", ":"))
        fields["requestBytes"] = len(serialized.encode("utf-8"))
    except (TypeError, ValueError, RecursionError, UnicodeError):
        pass
    return fields


async def traced_generate(step_context, *, purpose, request_profile=None, **kwargs):
    trace = ACTIVE_TRACE.get()
    if trace is None:
        return await step_context.native_capability.generate(**kwargs)
    trace.native_calls += 1
    call = trace.native_calls
    compiler = kwargs["compiler"]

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
    trace.emit("native_generate", "completed" if fields["resultStatus"] == "completed" else "returned",
               purpose=purpose, call=call, durationMs=round((perf_counter() - started) * 1000, 3), **fields)
    return result
