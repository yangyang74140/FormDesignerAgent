"""Persist serial work through the platform store without touching pipeline internals."""
from collections.abc import Mapping
from copy import deepcopy
import base64
import binascii
import inspect
import json

PIPELINE_KEY = "form_proposal_generation"
_PREFIX = "form-work.v3."


async def _await(value):
    return await value if inspect.isawaitable(value) else value


class WorkCheckpoint:
    def __init__(self, context, step_key, validate):
        self.context = context
        self.step_key = step_key
        self.validate = validate
        self.state = None
        self.stage = None
        self.replaying = False
        self._waiting = None
        self._answers = []
        self._answer_index = 0
        self._store = getattr(context, "checkpoint_store", None)
        self._run_id = getattr(context, "run_id", None)

    def _ready(self):
        if not self._run_id or not callable(getattr(self._store, "save", None)) or not callable(getattr(self._store, "load", None)):
            raise ValueError("当前平台缺少串行任务检查点存取能力；不能在澄清后重跑已完成生成。")

    async def save(self):
        self._ready()
        self.validate(self.state)
        from .component_workflow import _budget
        output = _budget({"version": "serial-work.v1", "step": self.step_key,
            "runId": str(self._run_id), "stage": self.stage, "state": self.state,
            "waiting": self._waiting, "answers": self._answers})
        reference = await _await(self._store.save(run_id=self._run_id, pipeline_key=PIPELINE_KEY,
            step_key=self.step_key, output=output))
        if (not isinstance(reference, Mapping) or reference.get("step_key") != self.step_key
                or reference.get("schema_version") != "v1" or not isinstance(reference.get("ref_id"), str)
                or not reference["ref_id"]):
            raise ValueError("平台返回的任务检查点引用不完整。")
        return dict(reference)

    async def restore(self):
        metadata = getattr(self.context, "resume_metadata", None) or {}
        key = metadata.get("clarification_key")
        if key is None:
            if metadata.get("clarification_answer"):
                raise ValueError("平台恢复信息缺少原生问题标识，不能重跑已完成生成。")
            return False
        if not isinstance(key, str) or not key.startswith(_PREFIX):
            raise ValueError("不兼容旧工作步骤的澄清恢复，不能重新生成已完成任务。")
        try:
            encoded = key[len(_PREFIX):]
            reference = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        except (ValueError, TypeError, UnicodeError, binascii.Error) as error:
            raise ValueError("任务检查点引用非法。") from error
        if (not isinstance(reference, dict) or reference.get("schema_version") != "v1"
                or not isinstance(reference.get("ref_id"), str) or not reference["ref_id"]):
            raise ValueError("恢复引用不属于当前串行工作步骤。")
        if reference.get("step_key") != self.step_key:
            if self.step_key == "form_work_assemble" and reference.get("step_key") == "form_work_process":
                self.validate(self.context.inputs)
                return False
            raise ValueError("恢复引用不属于当前串行工作步骤。")
        self._ready()
        saved = await _await(self._store.load(run_id=self._run_id, pipeline_key=PIPELINE_KEY, checkpoint=reference))
        if (not isinstance(saved, dict) or saved.get("version") != "serial-work.v1"
                or saved.get("step") != self.step_key or saved.get("runId") != str(self._run_id)
                or not isinstance(saved.get("waiting"), dict) or not isinstance(saved.get("answers"), list)):
            raise ValueError("缺少当前步骤完整的任务检查点，不能重跑前序模型。")
        from .component_workflow import _budget
        saved = _budget(saved)
        self.state, self.stage = saved["state"], saved["stage"]
        self._answers = saved.get("answers", [])
        self._answer_index = 0
        self._waiting = saved["waiting"]
        self._waiting["wireKey"] = key
        self.replaying = True
        self.validate(self.state)
        return True

    def begin(self, stage, state):
        """Adopt a completed state; the next task operates on its own detached copy."""
        self.stage, self.state = stage, state
        self._answers = []
        self._answer_index = 0

    async def ask(self, method, request, **kwargs):
        self.validate(self.state)
        question = {"method": method, "kwargs": deepcopy(kwargs)}
        if self._answer_index < len(self._answers):
            saved = self._answers[self._answer_index]
            if saved["question"] != question:
                raise ValueError("恢复后的前序业务问题发生变化。")
            self._answer_index += 1
            return deepcopy(saved["answer"])
        if self.replaying:
            if {key: value for key, value in self._waiting.items() if key != "wireKey"} != question:
                raise ValueError("恢复后的业务问题或候选发生变化，不能复用原回答。")
            wire_key = self._waiting["wireKey"]
        else:
            self._waiting = question
            reference = await self.save()
            encoded = base64.urlsafe_b64encode(json.dumps(reference, separators=(",", ":")).encode()).decode().rstrip("=")
            wire_key = _PREFIX + encoded
        answer = await request(**{**kwargs, "key": wire_key})
        self.validate(self.state)
        self.replaying = False
        self._waiting = None
        from .component_workflow import _answer_value, _native_answer
        if method == "request_group" and _answer_value(answer, "kind") == "group":
            key = _answer_value(answer, "group_key")
            turn = _answer_value(answer, "round")
            if isinstance(_answer_value(answer, "answers"), list) and (key is None or turn is None):
                raise ValueError("题组回答缺少组键或轮次。")
            if key is not None and key != wire_key:
                raise ValueError("回答不属于当前题组。")
            if turn is not None and (type(turn) is not int or not 1 <= turn <= kwargs["max_rounds"]):
                raise ValueError("题组回答轮次无效。")
            answer = _native_answer(answer)
            if turn == kwargs["max_rounds"] and any(child.get("kind") == "text" for child in answer.get("answers", {}).values()):
                raise ValueError("末轮不接受自定义文字。")
        self._answers.append({"question": question, "answer": _native_answer(answer)})
        self._answer_index += 1
        return answer
