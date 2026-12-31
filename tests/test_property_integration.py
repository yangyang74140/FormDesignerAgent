"""Exercise property output through the production compiler and event handler."""

from copy import deepcopy
import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from compiler_package import load_compiler_module

from test_form_field_list import assert_action_draft
import test_output_preview


class PropertyIntegrationTests(IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)


    def context(self):
        return {
            "requestId": "request-properties",
            "schemaVersion": "1.1.0",
            "target": {"schemaId": "form-1", "revision": "rev-1"},
            "selection": {"nodeId": "field-1"},
            "canvas": {"layoutMode": "flow", "deviceMode": "pc"},
            "currentSchema": {"schemaVersion": "1.1.0", "fields": [{
                "id": "field-1", "componentName": "Input", "props": {
                    "label": "说明", "name": "note", "placeholder": "",
                    "access": {"visible": True, "editable": True, "required": False,
                               "forbidManualInput": False},
                },
            }]},
            "resolvedProperties": {"field-1": {}},
            "history": {},
            "capabilities": {
                "supportedProposalContracts": ["form_change_proposal.v1"],
                "supportedPresentationKinds": ["shared.form-create-confirm", "shared.form-change-confirm"],
                "supportedActionVersions": ["1.0", "form_change_actions.v1"],
                "catalogVersion": "component-properties.v1",
                "actions": ["form.apply_property_change"],
                "components": {"Input": {"properties": {
                    "placeholder": {"title": "占位提示", "valueSchema": {"type": "string"},
                                    "operations": ["set", "query"]},
                }}},
                "nodePolicies": {"field-1": {"canRead": True, "canModify": True,
                                            "allowedProperties": ["placeholder"]}},
            },
            "supportedActionVersions": {"form.apply_property_change": ["form_property_actions.v1"]},
        }

    def ir(self, kind="property_changes", capability="form.property.change"):
        slots = {"use_selection": True, "property": "placeholder"}
        if kind == "property_changes":
            slots.update(operation="set", value="请输入说明")
        return {"plan_items": [
            {"capability": "proposal.begin", "slots": {"result_kind": kind, "summary": "调整提示"}},
            {"capability": capability, "slots": slots},
        ]}


    async def test_radio_colors_use_real_option_patches_before_enabling(self):
        from test_capability_profile import saved_dropdown_context
        workflow = load_compiler_module("component_workflow")
        components = load_compiler_module("components")
        for scenario in ("automatic", "chinese", "preserve", "generated"):
            with self.subTest(scenario=scenario):
                host = saved_dropdown_context("Radio.Group")
                field = host["currentSchema"]["fields"][0]
                field["props"]["options"]["dataSource"] = [
                    {"primaryKey": f"pk-{index}", "value": str(index + 1), "label": label,
                     "disabled": False, "activeKey": index == 0, "color": None, "unknown": "keep"}
                    for index, label in enumerate(("成功", "不通过", "待处理", "其他"))]
                field["props"]["options"]["nextValueSeed"] = 9
                confirmed = [{"property": "enableColor", "value": True}]
                expected = ["#52C41A", "#FF4D4F", "#FAAD14", "#722ED1"]
                if scenario == "chinese":
                    confirmed = [{"property": "options", "value": [
                        {"primaryKey": "pk-0", "color": "红色"},
                        {"primaryKey": "pk-1", "color": "蓝色"}]}]
                    expected[:2] = ["#FF0000", "#0000FF"]
                elif scenario == "preserve":
                    field["props"]["options"]["dataSource"][0]["color"] = "#123456"
                    expected[0] = "#123456"
                properties = [entry["property"] for entry in confirmed]
                if scenario == "generated":
                    properties.append("options")
                    expected[0] = "#FF0000"
                before, calls = deepcopy(host), []

                async def generate(**kwargs):
                    calls.append(kwargs)
                    self.assertNotIn("forbidden_fields", kwargs)
                    if kwargs["allowed_capabilities"][0]["capability"] == "form.work.plan":
                        return kwargs["compiler"]({"capability": "form.work.plan", "slots": {
                            "summary": "配置选项颜色", "request_intent": "field_change", "mode": "append",
                            "clarification_required": False, "items": [{
                                "operation": "property_changes", "label": "原姓名", "component_name": "Radio.Group",
                                "node_id": "existing", "requirements": "按要求配置颜色，其余自动配色",
                                "properties": properties, "confirmed": deepcopy(confirmed),
                            }]}}, None)
                    work = kwargs["input_data"]["component_work"]
                    known = {entry["property"]: entry["value"] for entry in work["confirmed"]}
                    entries = [{"capability": "form.property.change", "slots": {
                        "node_id": "existing", "property": "enableColor", "operation": "set",
                        "value": known["enableColor"]}}]
                    if scenario == "generated":
                        entries.append({"capability": "form.property.change", "slots": {
                            "node_id": "existing", "property": "options", "operation": "set",
                            "value": [{"primaryKey": "pk-0", "color": "红色"}]}})
                    return kwargs["compiler"]({"plan_items": entries}, None)

                step = SimpleNamespace(inputs="开启单选框选项颜色", context=host, run_id="radio-color-run",
                    native_capability=SimpleNamespace(generate=generate),
                    clarification=SimpleNamespace(request=AsyncMock(side_effect=AssertionError("不应询问已授权的自动配色"))))
                planned = await workflow._plan(step, "表单业务域")
                self.assertEqual(planned["status"], "completed", planned)
                self.assertEqual(set(planned["output"]["items"][0]["properties"]), {"options", "enableColor"})
                step.inputs = planned["output"]
                snapshots = {}

                async def save(**kwargs):
                    reference = str(len(snapshots) + 1)
                    snapshots[reference] = deepcopy(kwargs["output"])
                    return {"ref_id": reference, "step_key": kwargs["step_key"], "schema_version": "v1"}

                async def load(**kwargs):
                    return deepcopy(snapshots[kwargs["checkpoint"]["ref_id"]])

                step.checkpoint_store = SimpleNamespace(save=save, load=load)
                processed = await workflow._serial_tasks(step, "表单业务域")
                self.assertEqual(processed["status"], "completed", processed)
                step.inputs = processed["output"]
                assembled = await workflow._assemble(step)
                self.assertEqual(assembled["status"], "completed", assembled)
                proposal = json.loads("".join(assembled["output"]["proposalChunks"]))
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual([action["payload"]["property"] for action in proposal["actions"]], ["options", "enableColor"])
                patch, toggle = proposal["actions"]
                self.assertEqual(toggle["dependsOn"], [patch["actionId"]])
                self.assertEqual(patch["preconditions"]["before"]["value"], before["currentSchema"]["fields"][0]["props"]["options"])
                candidate = deepcopy(field)
                rules = components.get_component_rules("Radio.Group")
                for action in proposal["actions"]:
                    payload = action["payload"]
                    rules.simulate(candidate, payload["property"], {"exists": True, "value": payload["value"]})
                self.assertEqual([option["color"] for option in candidate["props"]["options"]["dataSource"]], expected)
                self.assertTrue(candidate["props"]["options"]["isColor"])
                self.assertEqual(candidate["props"]["defaultValue"], "1")
                self.assertTrue(all(option["unknown"] == "keep" for option in candidate["props"]["options"]["dataSource"]))
                self.assertEqual(host, before)
                self.assertEqual(len(calls), 2)
                step.clarification.request.assert_not_awaited()

    async def test_radio_to_cascader_clarification_checkpoint_resume_and_atomic_proposal(self):
        from test_component_replacement import cascader_context, province_options
        workflow = load_compiler_module("component_workflow")
        for scenario in ("config_only", "plan_aliases", "flat_default", "wrong_node", "wrong_type"):
            invalid_identity = scenario in {"wrong_node", "wrong_type"}
            with self.subTest(scenario=scenario):
                class Waiting(Exception):
                    pass

                host, calls, requests, snapshots = cascader_context(), [], [], {}
                fill = load_compiler_module("components.definitions.CascaderSelect").option_fill(province_options())
                if scenario == "flat_default":
                    host["currentSchema"]["fields"][0]["props"]["defaultValue"] = "1"
                before = deepcopy(host)

                async def generate(**kwargs):
                    calls.append(kwargs)
                    self.assertNotIn("forbidden_fields", kwargs)
                    if kwargs["allowed_capabilities"][0]["capability"] == "form.work.plan":
                        initial = len(calls) == 1
                        slots = {"summary": "为城市配置省市", "request_intent": "field_change", "mode": "append",
                            "clarification_required": initial, "items": [{
                                "operation": "form_actions", "capability": "form.convert_component", "label": "城市",
                                "component_name": "Radio.Group", "target_component_name": "CascaderSelect",
                                "node_id": "existing", "requirements": "转换城市为级联选择，推荐三个省，每省三个城市",
                                "properties": ["options"],
                                "confirmed": [], "cascader_options": deepcopy(fill),
                            }]}
                        if initial:
                            slots.update(question="是否将城市改为级联选择，并由AI推荐三个省、每省三个城市？",
                                         choices=["确认转换并推荐省市"])
                        ir = {"capability": "form.work.plan", "slots": slots}
                    else:
                        schema = next(entry["slots_schema"] for entry in kwargs["allowed_capabilities"]
                                      if entry["capability"] == "form.convert_component")
                        self.assertIn("entries", schema["properties"]["payload"]["properties"]["props"]["properties"]["options"]["properties"])
                        payload = {"props": {"options": deepcopy(fill)}}
                        if scenario == "plan_aliases":
                            payload = {"node_id": "existing", "component_name": "Radio.Group",
                                "target_component_name": "CascaderSelect", "properties": payload["props"]}
                        elif scenario == "wrong_node":
                            payload["node_id"] = "wrong"
                        elif scenario == "wrong_type":
                            payload["componentName"] = "Radio.Group"
                        ir = {"plan_items": [{"capability": "form.convert_component", "slots": {"payload": payload}}]}
                    return kwargs["compiler"](ir, None)

                async def save(**kwargs):
                    reference = str(len(snapshots) + 1)
                    snapshots[reference] = deepcopy(kwargs["output"])
                    return {"ref_id": reference, "step_key": kwargs["step_key"], "schema_version": "v1"}

                async def load(**kwargs):
                    return deepcopy(snapshots[kwargs["checkpoint"]["ref_id"]])

                async def question(**kwargs):
                    requests.append(deepcopy(kwargs))
                    answer = getattr(step, "resume_metadata", {}).get("clarification_answer")
                    if not answer:
                        raise Waiting()
                    self.assertEqual(kwargs["key"], step.resume_metadata["clarification_key"])
                    step.resume_metadata = {}
                    return answer

                step = SimpleNamespace(context=host, inputs="城市配置三个省，每省三个城市", run_id="conversion-resume",
                    native_capability=SimpleNamespace(generate=generate), clarification=SimpleNamespace(request=question),
                    checkpoint_store=SimpleNamespace(save=save, load=load))
                result = await workflow._plan(step, "表单业务域")
                self.assertEqual(result["status"], "completed", result)
                step.inputs = result["output"]
                with self.assertRaises(Waiting):
                    await workflow._serial_tasks(step, "表单业务域")
                self.assertEqual(len(calls), 1)
                step.resume_metadata = {"clarification_key": requests[-1]["key"], "clarification_answer": {
                    "kind": "selected", "selected_option_id": requests[-1]["options"][0]["id"]}}
                if invalid_identity:
                    result = await workflow._serial_tasks(step, "表单业务域")
                    self.assertEqual(result["status"], "failed", result)
                    key = "node_id" if scenario == "wrong_node" else "componentName"
                    self.assertEqual(result["diagnostics"][0]["path"], f"$.plan_items[0].slots.payload.{key}")
                    self.assertNotIn("actions", result)
                else:
                    with self.assertRaises(Waiting):
                        await workflow._serial_tasks(step, "表单业务域")
                    if scenario == "flat_default":
                        self.assertEqual(requests[-1]["options"][0]["id"], "none")
                        step.resume_metadata = {"clarification_key": requests[-1]["key"], "clarification_answer": {
                            "kind": "selected", "selected_option_id": "none"}}
                        with self.assertRaises(Waiting):
                            await workflow._serial_tasks(step, "表单业务域")
                    self.assertEqual(requests[-1]["options"][0]["id"], "continue")
                    self.assertEqual(len(calls), 3)
                    step.resume_metadata = {"clarification_key": requests[-1]["key"], "clarification_answer": {
                        "kind": "selected", "selected_option_id": "continue"}}
                    result = await workflow._serial_tasks(step, "表单业务域")
                    self.assertEqual(result["status"], "completed", result)
                    step.inputs = result["output"]
                    result = await workflow._assemble(step)
                    self.assertEqual(result["status"], "completed", result)
                    proposal = json.loads("".join(result["output"]["proposalChunks"]))
                    self.assertEqual(proposal["status"], "ready", proposal)
                    action, = proposal["actions"]
                    self.assertEqual(action["action"], "form.convert_component")
                    self.assertEqual(action["payload"]["nodeId"], "existing")
                    self.assertEqual(action["payload"]["componentName"], "CascaderSelect")
                    self.assertEqual(action["payload"]["props"]["options"], province_options())
                    self.assertEqual(proposal["presentation"]["kind"], "shared.form-change-confirm")
                    self.assertEqual(len(calls), 3)
                self.assertEqual(host, before)

    async def test_cascader_replacement_uses_one_atomic_property_action(self):
        from test_capability_profile import host, policy
        workflow = load_compiler_module("component_workflow")
        context, node_id = host(), "fld_EzWznCzO"
        context["currentSchema"]["fields"][0].update(id=node_id, componentName="CascaderSelect", props={
            "label": "城市", "name": "city", "multiple": False, "defaultValue": ["old", "city"],
            "options": {"dataSource": [{"label": "原省", "value": "old", "code": 1,
                "children": [{"label": "原市", "value": "city", "code": 2}]}]},
        })
        context["selection"]["nodeId"] = node_id
        context["nodePolicies"] = {node_id: policy("CascaderSelect")}
        original = deepcopy(context)
        tree = [{"label": label, "value": value, "children": [
            {"label": city_label, "value": city_value} for city_label, city_value in cities]}
            for label, value, cities in (
                ("浙江省", "zhejiang", (("杭州市", "hangzhou"), ("宁波市", "ningbo"), ("温州市", "wenzhou"))),
                ("江苏省", "jiangsu", (("南京市", "nanjing"), ("苏州市", "suzhou"), ("无锡市", "wuxi"))),
                ("广东省", "guangdong", (("广州市", "guangzhou"), ("深圳市", "shenzhen"), ("珠海市", "zhuhai"))),
            )]
        calls = []
        fill = load_compiler_module("components.definitions.CascaderSelect").option_fill({"dataSource": tree})

        async def generate(**kwargs):
            calls.append(kwargs)
            self.assertNotIn("forbidden_fields", kwargs)
            self.assertEqual(kwargs["allowed_capabilities"][0]["capability"], "form.work.plan",
                             "已校验的级联填空不能再调用component_generation复述IR")
            initial = len(calls) == 1
            item = {"operation": "property_changes", "label": "城市", "component_name": "CascaderSelect",
                    "node_id": node_id, "requirements": "替换静态数据源为3省每省3市，变化时清空默认值",
                    "properties": ["options"], "confirmed": []}
            if not initial:
                item["cascader_options"] = deepcopy(fill)
            slots = {"summary": "重配城市数据源", "request_intent": "field_change", "mode": "append",
                     "clarification_required": initial, "items": [item]}
            if initial:
                slots.update(question="请选择省份，是否由我建议城市？",
                    choices=["广东省、江苏省、浙江省，城市由你按常见地级市建议"])
            return kwargs["compiler"]({"capability": "form.work.plan", "slots": slots}, None)

        snapshots = {}

        async def save(**kwargs):
            reference = str(len(snapshots) + 1)
            snapshots[reference] = deepcopy(kwargs["output"])
            return {"ref_id": reference, "step_key": kwargs["step_key"], "schema_version": "v1"}

        async def load(**kwargs):
            return deepcopy(snapshots[kwargs["checkpoint"]["ref_id"]])

        class Waiting(Exception):
            pass

        requests = []

        async def question(**kwargs):
            requests.append(deepcopy(kwargs))
            answer = getattr(step, "resume_metadata", {}).get("clarification_answer")
            if not answer:
                raise Waiting()
            self.assertEqual(kwargs["key"], step.resume_metadata["clarification_key"])
            step.resume_metadata = {}
            return answer

        step = SimpleNamespace(inputs="帮我重配城市的数据源，只配置3个省份，每个省3个城市", context=context,
            run_id="cascader-run", native_capability=SimpleNamespace(generate=generate),
            checkpoint_store=SimpleNamespace(save=save, load=load), clarification=SimpleNamespace(request=question))
        result = await workflow._plan(step, "表单业务域")
        self.assertEqual(result["status"], "completed", result)
        step.inputs = result["output"]
        with self.assertRaises(Waiting):
            await workflow._serial_tasks(step, "表单业务域")
        self.assertEqual(len(calls), 1)
        step.resume_metadata = {"clarification_key": requests[-1]["key"], "clarification_answer": {
            "kind": "selected", "selected_option_id": requests[-1]["options"][0]["id"]}}
        result = await workflow._serial_tasks(step, "表单业务域")
        self.assertEqual(result["status"], "completed", result)
        step.inputs = result["output"]
        item, = step.inputs["items"]
        self.assertEqual(item["confirmed"], [{"property": "options", "value": {"dataSource": tree}}])
        self.assertFalse(item.get("configuration_complete"))
        self.assertEqual(item["resolvedPlanProperties"], ["options"])
        self.assertEqual(item["completedGroups"], len(item["groups"]))
        result = await workflow._assemble(step)
        self.assertEqual(result["status"], "completed", result)
        proposal = json.loads("".join(result["output"]["proposalChunks"]))
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(json.loads(json.dumps(proposal, ensure_ascii=False, allow_nan=False)), proposal)
        self.assertEqual(proposal["presentation"]["kind"], "shared.form-change-confirm")
        action, = proposal["actions"]
        self.assertEqual(action["payload"], {"nodeId": node_id, "componentName": "CascaderSelect",
            "property": "options", "operation": "set", "value": {"dataSource": tree}})
        self.assertEqual(set(action["preconditions"]["before"]["value"]), {"options", "defaultValue"})
        self.assertTrue(any("清空默认值" in effect for effect in action["display"]["effects"]))
        self.assertEqual(context, original)
        self.assertEqual(len(calls), 2)
        self.assertTrue(requests)
        corrupted = deepcopy(step.inputs)
        province = corrupted["items"][0]["fragments"][0]["slots"]["value"]["dataSource"][0]
        province["options"] = province.pop("children")
        step.inputs = corrupted
        failed_assembly = await workflow._assemble(step)
        self.assertEqual(failed_assembly["status"], "completed", failed_assembly)
        rejected = json.loads("".join(failed_assembly["output"]["proposalChunks"]))
        self.assertEqual(rejected["status"], "unsupported", rejected)
        self.assertFalse(rejected.get("actions"))
        self.assertEqual(rejected["diagnostics"][0]["code"], "INVALID_CASCADER_OPTIONS")
        self.assertEqual(context, original)

    async def test_native_plan_fills_require_real_cascader_and_compile_before_freezing(self):
        from test_capability_profile import host, policy, restrict
        workflow = load_compiler_module("component_workflow")
        cascade = load_compiler_module("components.definitions.CascaderSelect")
        context = host()
        context["currentSchema"]["fields"][0].update(componentName="CascaderSelect", props={
            "label": "城市", "name": "city", "options": {"dataSource": []}})
        context["nodePolicies"]["existing"] = policy("CascaderSelect")
        value = [{"label": "省", "value": "p", "children": [{"label": "市", "value": "c",
            "children": [{"label": "区", "value": 0, "disabled": True}]}]}]
        fill = cascade.option_fill(value)
        base = {"capability": "form.work.plan", "slots": {
            "summary": "配置城市", "request_intent": "field_change", "mode": "append",
            "clarification_required": False, "items": [{"operation": "property_changes",
                "label": "城市", "node_id": "existing", "component_name": "CascaderSelect",
                "requirements": "配置多级静态数据源", "properties": ["options"],
                "confirmed": [], "cascader_options": fill}]}}
        mutations = ("valid", "raw_tree", "raw_array", "confirmed_tree", "confirmed_fill", "self_resolved", "root",
            "slots", "item", "wrong_capability", "wrong_node", "wrong_component", "wrong_property",
            "create", "unsupported", "bad_label", "bad_value", "bad_disabled", "unknown",
            "self_parent", "future_parent", "missing_parent", "duplicate", "deep", "large",
            "locked", "denied_node", "denied_property", "other_confirmed", "valid_metadata")
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                current, ir = deepcopy(context), deepcopy(base)
                item = ir["slots"]["items"][0]
                entries = item["cascader_options"]["entries"]
                if mutation in {"raw_tree", "raw_array"}:
                    item["cascader_options"] = {"dataSource": value} if mutation == "raw_tree" else value
                elif mutation in {"confirmed_tree", "confirmed_fill"}:
                    item["confirmed"] = [{"property": "options", "value": {"dataSource": value}
                                          if mutation == "confirmed_tree" else fill}]
                elif mutation == "self_resolved":
                    item["resolvedPlanProperties"] = ["options"]
                elif mutation in {"root", "slots", "item"}:
                    {"root": ir, "slots": ir["slots"], "item": item}[mutation]["children"] = []
                elif mutation == "wrong_capability":
                    ir["capability"] = "form.property.change"
                elif mutation == "wrong_node":
                    item["node_id"] = "forged"
                elif mutation == "wrong_component":
                    current["currentSchema"]["fields"][0]["componentName"] = "Input"
                elif mutation == "wrong_property":
                    item["properties"] = ["placeholder"]
                elif mutation in {"create", "unsupported"}:
                    item["operation"] = mutation
                elif mutation in {"bad_label", "bad_value", "bad_disabled"}:
                    entries[0][mutation.removeprefix("bad_")] = 1 if mutation == "bad_disabled" else False
                elif mutation == "unknown":
                    entries[0]["url"] = "https://example.invalid"
                elif mutation in {"self_parent", "future_parent"}:
                    entries[1]["parent"] = 1 if mutation == "self_parent" else 2
                elif mutation == "missing_parent":
                    entries[0].pop("parent")
                elif mutation == "duplicate":
                    entries.append(deepcopy(entries[0]))
                elif mutation in {"deep", "large"}:
                    item["cascader_options"]["entries"] = [{"label": "层", "value": str(i),
                        "parent": i - 1 if mutation == "deep" and i else None}
                        for i in range(17 if mutation == "deep" else 1001)]
                elif mutation == "locked":
                    current["nodePolicies"]["existing"]["lockedProperties"] = ["options"]
                elif mutation == "denied_node":
                    current["nodePolicies"]["existing"]["canModify"] = False
                elif mutation == "denied_property":
                    restrict(current, {"components": {"CascaderSelect": {"properties": {"options": None}}}})
                elif mutation == "other_confirmed":
                    item["confirmed"].append({"property": "placeholder", "value": {"children": []}})
                elif mutation == "valid_metadata":
                    current["currentSchema"]["fields"][0]["props"]["options"] = {"dataSource": deepcopy(value)}
                    current["currentSchema"]["fields"][0]["props"]["options"]["dataSource"][0]["code"] = 1
                before, original_ir = deepcopy(current), deepcopy(ir)
                effects = SimpleNamespace(save=AsyncMock(), load=AsyncMock(), apply=Mock())

                async def generate(**kwargs):
                    self.assertNotIn("forbidden_fields", kwargs)
                    schema = kwargs["allowed_capabilities"][0]["slots_schema"]
                    self.assertIn("entries", schema["properties"]["items"]["items"]["properties"]["cascader_options"]["properties"])
                    if mutation == "valid":
                        invalid = deepcopy(ir)
                        invalid["slots"]["items"][0]["cascader_options"]["entries"][1]["parent"] = 1
                        failure = kwargs["compiler"](invalid, None)
                        self.assertEqual(failure["status"], "failed", failure)
                        changed = deepcopy(ir)
                        changed["slots"]["items"][0]["cascader_options"]["entries"][1]["label"] = "其他城市"
                        failure = kwargs["compiler"](changed, None)
                        self.assertEqual(failure["status"], "failed", failure)
                        self.assertEqual(failure["diagnostics"][0]["code"], "CASCADER_REPAIR_CHANGED")
                        flat = deepcopy(ir)
                        flat["slots"]["items"][0].update(operation="form_actions", capability="form.convert_component",
                            target_component_name="SelectSingle", confirmed=[{"property": "options", "value": [
                                {"label": "广东省", "value": "1"}]}])
                        flat["slots"]["items"][0].pop("cascader_options")
                        self.assertEqual(workflow._assemble_plan_fills(flat,
                            load_compiler_module("proposal").normalize_host_context(current)), flat)
                    return kwargs["compiler"](ir, None)

                step = SimpleNamespace(inputs="配置城市静态选项", context=current,
                    native_capability=SimpleNamespace(generate=generate), checkpoint_store=effects)
                with patch.object(workflow, "_freeze_plan", wraps=workflow._freeze_plan) as freeze:
                    result = await workflow._plan(step, "表单业务域")
                if mutation in {"valid", "valid_metadata"}:
                    self.assertEqual(result["status"], "completed", result)
                    self.assertEqual(result["output"]["items"][0]["confirmed"][0]["value"], {"dataSource": value})
                    self.assertNotIn("cascader_options", result["output"]["items"][0])
                    self.assertEqual(result["output"]["items"][0]["resolvedPlanProperties"], ["options"])
                    freeze.assert_called_once()
                else:
                    self.assertEqual(result["status"], "failed", result)
                    self.assertFalse(result.get("output"))
                    freeze.assert_not_called()
                effects.save.assert_not_awaited()
                effects.load.assert_not_awaited()
                effects.apply.assert_not_called()
                self.assertEqual(current, before)
                self.assertEqual(ir, original_ir)

        async def unrelated(**kwargs):
            if kwargs["allowed_capabilities"][0]["capability"] == "form.work.plan":
                ir = deepcopy(base)
                ir["slots"]["items"][0].update(properties=["showSearch"], confirmed=[])
                ir["slots"]["items"][0].pop("cascader_options")
            else:
                self.assertNotIn("forbidden_fields", kwargs)
                ir = {"plan_items": [{"capability": "form.property.change", "slots": {
                    "node_id": "existing", "property": "showSearch", "operation": "set", "value": True}}]}
            return kwargs["compiler"](ir, None)

        step = SimpleNamespace(inputs="开启城市搜索", context=context,
            native_capability=SimpleNamespace(generate=unrelated))
        planned = await workflow._plan(step, "表单业务域")
        normalized = load_compiler_module("proposal").normalize_host_context(context)
        result = await workflow._generate_group(step, planned["output"], normalized, 0, "表单业务域")
        self.assertEqual(result["status"], "completed", result)

    async def test_options_direct_construction_requires_validated_fill_and_resolved_group(self):
        from test_capability_profile import host, policy, change
        workflow = load_compiler_module("component_workflow")
        structured = load_compiler_module("structured_work")
        context = host()
        context["currentSchema"]["fields"][0].update(componentName="CascaderSelect", props={
            "label": "城市", "name": "city", "options": {"dataSource": []}})
        context["nodePolicies"]["existing"] = policy("CascaderSelect")
        value = {"dataSource": [{"label": "省", "value": "p"}]}
        fill = {"entries": [{"label": "省", "value": "p", "parent": None}]}
        for scenario in ("missing_fill", "incomplete_group", "unresolved_group", "reference", "complete_group",
                         "SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            with self.subTest(scenario=scenario):
                current, calls = deepcopy(context), []
                flat = scenario in {"SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"}
                component = scenario if flat else "CascaderSelect"
                if flat:
                    current["currentSchema"]["fields"][0].update(componentName=component, props={
                        "label": "城市", "name": "city", "options": {"dataSource": [
                            {"primaryKey": "old", "label": "原选项", "value": "1"}]}})
                    current["nodePolicies"]["existing"] = policy(component)
                expected = [change("options", [{"primaryKey": "old", "label": "新选项"}] if flat else value)]
                if scenario in {"incomplete_group", "unresolved_group", "complete_group"}:
                    expected.append(change("showSearch", True))

                async def generate(**kwargs):
                    calls.append(kwargs)
                    if kwargs["allowed_capabilities"][0]["capability"] != "form.work.plan":
                        self.assertNotEqual(scenario, "complete_group", "完整合法组不应重复调用模型")
                        generated = deepcopy(expected)
                        if not flat:
                            generated[0]["slots"]["value"] = deepcopy(fill)
                        return kwargs["compiler"]({"plan_items": generated}, None)
                    item = {"operation": "property_changes", "label": "城市", "component_name": component,
                            "node_id": "existing", "requirements": "配置当前字段", "properties": ["options"],
                            "confirmed": []}
                    if flat:
                        item.update(configuration_complete=True, confirmed=[{
                            "property": "options", "value": [{"primaryKey": "old", "label": "新选项"}]}])
                    elif scenario == "missing_fill":
                        item["configuration_complete"] = True
                    else:
                        item["cascader_options"] = deepcopy(fill)
                    if scenario in {"incomplete_group", "unresolved_group", "complete_group"}:
                        item["properties"].append("showSearch")
                        if scenario != "incomplete_group":
                            item["confirmed"].append({"property": "showSearch", "value": True})
                        if scenario == "complete_group":
                            item["configuration_complete"] = True
                    if scenario == "reference":
                        item["references"] = [{"node_id": "existing", "property": "label"}]
                    return kwargs["compiler"]({"capability": "form.work.plan", "slots": {
                        "summary": "更新字段", "request_intent": "field_change", "mode": "append",
                        "clarification_required": False, "items": [item]}}, None)

                step = SimpleNamespace(inputs="更新当前字段配置", context=current,
                    native_capability=SimpleNamespace(generate=generate))
                result = await workflow._plan(step, "表单业务域")
                self.assertEqual(result["status"], "completed", result)
                data = result["output"]
                item, = data["items"]
                normalized = load_compiler_module("proposal").normalize_host_context(current)
                group = item["groups"][0]
                entries = structured.structured_entries(item, group, 0, workflow._known_values(item), host=normalized)
                if scenario == "complete_group":
                    self.assertEqual(entries, expected)
                    for mutation in ("missing_node", "wrong_component", "missing_value", "conflicting_operation"):
                        bad_item, bad_host = deepcopy(item), deepcopy(normalized)
                        if mutation == "missing_node":
                            bad_item["node_id"] = "forged"
                        elif mutation == "wrong_component":
                            bad_host["currentSchema"]["fields"][0]["componentName"] = "Input"
                        elif mutation == "missing_value":
                            bad_item["confirmed"] = []
                        else:
                            bad_item["frozenOperations"] = [{"node_id": "existing", "property": "options",
                                                             "operation": "clear"}]
                        self.assertIsNone(structured.structured_entries(bad_item, group, 0,
                            workflow._known_values(bad_item), host=bad_host), mutation)
                else:
                    self.assertIsNone(entries)
                result = await workflow._generate_group(step, data, normalized, 0, "表单业务域")
                self.assertEqual(result["status"], "completed", result)
                self.assertEqual(result["output"]["pending"]["entries"], expected)
                self.assertEqual(len(calls), 1 if scenario == "complete_group" else 2)

    async def test_cascader_direct_fill_preserves_completion_and_business_gates(self):
        from test_capability_profile import host, policy, restrict
        workflow = load_compiler_module("component_workflow")
        cascade = load_compiler_module("components.definitions.CascaderSelect")
        context = host()
        tree = {"dataSource": [{"label": "省", "value": 0, "code": 10, "children": [
            {"label": "市", "value": "02", "children": [], "code": 20}]}], "seed": 9}
        context["currentSchema"]["fields"][0].update(componentName="CascaderSelect", props={
            "label": "城市", "name": "city", "options": tree, "defaultValue": [0, "02"]})
        context["nodePolicies"]["existing"] = policy("CascaderSelect")
        fill = cascade.option_fill(tree)
        cases = {"same": ("no_change", None), "clear": ("ready", None),
                 "default_lock": ("unsupported", "PROPERTY_READ_ONLY"),
                 "no_default_clear": ("unsupported", "OPERATION_UNSUPPORTED"),
                 "persisted": ("unsupported", "SAVED_CASCADER_IDENTITY_LOCKED"),
                 "typed_value": ("unsupported", "SAVED_CASCADER_IDENTITY_LOCKED"),
                 "leaf_identity": ("unsupported", "SAVED_CASCADER_IDENTITY_LOCKED"),
                 "reference": ("unsupported", "CASCADER_REFERENCE_CHECK_REQUIRED"),
                 "formula": ("unsupported", "INTERFACE_CONFIGURATION_DEFERRED"),
                 "conflicting_default": ("unsupported", None)}
        for scenario, (status, code) in cases.items():
            with self.subTest(scenario=scenario):
                current, target = deepcopy(context), deepcopy(fill)
                if scenario not in {"same", "conflicting_default"}:
                    target = {"entries": []}
                if scenario == "default_lock":
                    current["nodePolicies"]["existing"]["lockedProperties"] = ["defaultValue"]
                elif scenario == "no_default_clear":
                    restrict(current, {"components": {"CascaderSelect": {"properties": {
                        "defaultValue": {"operations": ["set"]}}}}})
                elif scenario in {"persisted", "typed_value", "leaf_identity"}:
                    current["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-city"
                    if scenario == "typed_value":
                        target = deepcopy(fill)
                        target["entries"][0]["value"] = "0"
                    elif scenario == "leaf_identity":
                        target = deepcopy(fill)
                        target["entries"].append({"label": "区", "value": "district", "parent": 1})
                elif scenario == "reference":
                    current["currentSchema"]["props"] = {"formula": "city + 1"}
                elif scenario == "formula":
                    current["currentSchema"]["fields"][0]["props"]["defaultValueConfig"] = "formula"
                elif scenario == "conflicting_default":
                    target["entries"][0]["label"] = "新省"
                before = deepcopy(current)
                calls = []

                async def generate(**kwargs):
                    calls.append(kwargs)
                    self.assertEqual(kwargs["allowed_capabilities"][0]["capability"], "form.work.plan",
                                     "完整填空不能通过模型复述绕过原业务校验")
                    item = {"operation": "property_changes", "label": "城市", "component_name": "CascaderSelect",
                            "node_id": "existing", "requirements": "更新完整静态数据源", "properties": ["options"],
                            "confirmed": [], "cascader_options": target}
                    if scenario == "conflicting_default":
                        item.update(properties=["options", "defaultValue"], configuration_complete=True,
                            confirmed=[{"property": "defaultValue", "value": [0, "02"]}])
                    return kwargs["compiler"]({"capability": "form.work.plan", "slots": {
                        "summary": "更新城市数据源", "request_intent": "field_change", "mode": "append",
                        "clarification_required": False, "items": [item]}}, None)

                step = SimpleNamespace(inputs="按已明确配置更新城市", context=current,
                    native_capability=SimpleNamespace(generate=generate), run_id="cascader-direct-gates")
                result = await workflow._plan(step, "表单业务域")
                self.assertEqual(result["status"], "completed", result)
                data = result["output"]
                item, = data["items"]
                self.assertEqual(item["resolvedPlanProperties"], ["options"])
                normalized = load_compiler_module("proposal").normalize_host_context(current)
                result = await workflow._generate_group(step, data, normalized, 0, "表单业务域")
                self.assertEqual(result["status"], "completed", result)
                data = result["output"]
                expected = cascade.assemble_option_fill(target)
                cascade.preserve_empty_children(expected, normalized["currentSchema"]["fields"][0])
                self.assertEqual(data["pending"]["entries"][0]["slots"]["value"], expected)
                step.inputs = data
                result = await workflow._accept_group(step, data, normalized, 0, 0, "表单业务域")
                self.assertEqual(result["status"], "completed", result)
                step.inputs = result["output"]
                result = await workflow._assemble(step)
                self.assertEqual(result["status"], "completed", result)
                proposal = json.loads("".join(result["output"]["proposalChunks"]))
                self.assertEqual(proposal["status"], status, proposal)
                if code:
                    self.assertEqual(proposal["diagnostics"][0]["code"], code, proposal)
                if scenario == "clear":
                    action, = proposal["actions"]
                    self.assertEqual(action["payload"]["value"], {"dataSource": []})
                    self.assertEqual(action["preconditions"]["before"]["value"]["defaultValue"], [0, "02"])
                else:
                    self.assertFalse(proposal.get("actions"), proposal)
                self.assertEqual(len(calls), 1)
                self.assertEqual(current, before)

    async def test_cascader_fill_compiles_empty_metadata_types_and_revision_without_raw_tree(self):
        from test_capability_profile import host, policy, compile_proposal, property_ir, change
        workflow = load_compiler_module("component_workflow")
        cascade = load_compiler_module("components.definitions.CascaderSelect")
        context = host()
        tree = {"dataSource": [{"label": "根", "value": 0, "code": 10, "children": [
            {"label": "叶", "value": "02", "children": [], "disabled": False, "code": 20}]}], "seed": 9}
        context["currentSchema"]["fields"][0].update(componentName="CascaderSelect", props={
            "label": "城市", "name": "city", "defaultValue": [0, "02"], "options": tree})
        context["nodePolicies"]["existing"] = policy("CascaderSelect")
        normalized = load_compiler_module("proposal").normalize_host_context(context)
        item = workflow._canonical_item({"operation": "property_changes", "component_name": "CascaderSelect",
            "node_id": "existing", "label": "城市", "requirements": "配置数据源", "properties": ["options"],
            "confirmed": []}, normalized, 1)
        menu, _ = workflow._menu(item, ["options"], normalized, 0)
        fill = cascade.option_fill(tree)
        original = deepcopy(context)
        for clear in (False, True):
            raw = {"plan_items": [change("options", {"entries": []} if clear else deepcopy(fill))]}
            raw_before = deepcopy(raw)
            generated = workflow._assemble_fragment_fills(raw, item, ["options"], normalized)
            entries = workflow._validate_fragment(generated, item, ["options"], normalized, 0, menu)
            value = entries[0]["slots"]["value"]
            if not clear:
                self.assertEqual(value["dataSource"][0]["value"], 0)
                self.assertEqual(value["dataSource"][0]["children"][0]["value"], "02")
                self.assertEqual(value["dataSource"][0]["children"][0]["children"], [])
            proposal = compile_proposal(context, property_ir(*entries))
            self.assertEqual(proposal["status"], "ready" if clear else "no_change", proposal)
            self.assertEqual(raw, raw_before)
        action = {"actionId": "options-1", "action": "form.apply_property_change", "payload": {
            "nodeId": "existing", "componentName": "CascaderSelect", "property": "options", "operation": "set",
            "value": {"dataSource": []}}}
        normalized["proposalDraft"] = {"actions": [action]}
        for value in (fill, {"dataSource": []}):
            ir = {"plan_items": [{"capability": "proposal.begin", "slots": {"draft_revision": {
                "updates": [{"action_id": "options-1", "payload": {**action["payload"], "value": deepcopy(value)}}]}}}]}
            if "entries" not in value:
                with self.assertRaises(workflow.Rejected):
                    workflow._assemble_revision_fills(ir, normalized)
            else:
                result = workflow._assemble_revision_fills(ir, normalized)
                actual = result["plan_items"][0]["slots"]["draft_revision"]["updates"][0]["payload"]["value"]
                self.assertEqual(actual["dataSource"][0]["value"], 0)
                self.assertEqual(ir["plan_items"][0]["slots"]["draft_revision"]["updates"][0]["payload"]["value"], fill)
        self.assertEqual(context, original)
        for value in (False, 0.0, 1, -1, "0"):
            invalid = deepcopy(fill)
            invalid["entries"][1]["parent"] = value
            with self.subTest(parent=value), self.assertRaises(workflow.Rejected):
                cascade.assemble_option_fill(invalid)

        for scenario in ("property", "conversion"):
            with self.subTest(revision=scenario):
                current = deepcopy(context)
                expected = {"dataSource": [{"label": "广东省", "value": "p", "children": [
                    {"label": "珠海市", "value": 0}]}]}
                target_fill = cascade.option_fill(expected)
                if scenario == "conversion":
                    from test_component_replacement import cascader_context
                    current = cascader_context()
                    current["currentSchema"]["fields"][0]["componentName"] = "Input"
                    current["currentSchema"]["fields"][0]["props"] = {"label": "城市", "name": "city"}
                    current["nodePolicies"]["existing"] = {**policy("Input"), "canConvert": True}
                    draft_ir = {"plan_items": [{"capability": "proposal.begin", "slots": {
                        "summary": "转换为级联", "result_kind": "form_actions"}},
                        {"capability": "form.convert_component", "slots": {"payload": {
                            "nodeId": "existing", "componentName": "CascaderSelect", "props": {
                                "options": {"dataSource": [{"label": "原省", "value": "old"}]}}}}}]}
                    operation = {"operation": "form_actions", "capability": "form.convert_component",
                        "component_name": "Input", "target_component_name": "CascaderSelect"}
                else:
                    draft_ir = property_ir(change("options", {"dataSource": [{"label": "原省", "value": "old"}]}))
                    operation = {"operation": "property_changes", "component_name": "CascaderSelect"}
                draft = compile_proposal(current, draft_ir)
                self.assertEqual(draft["status"], "ready", draft)
                current["proposalDraft"] = draft
                before = deepcopy(current)
                calls, snapshots = [], {}

                async def generate(**kwargs):
                    calls.append(kwargs)
                    self.assertNotIn("forbidden_fields", kwargs)
                    if kwargs["allowed_capabilities"][0]["capability"] == "form.work.plan":
                        ir = {"capability": "form.work.plan", "slots": {
                            "summary": "调整待确认城市", "request_intent": "field_change", "mode": "append",
                            "clarification_required": False, "base_proposal_id": draft["proposalId"], "items": [{
                                **operation, "label": "城市", "node_id": "existing", "requirements": "调整待确认数据源",
                                "properties": ["options"], "confirmed": []}]}}
                    else:
                        payload = deepcopy(draft["actions"][0]["payload"])
                        if scenario == "conversion":
                            payload["props"]["options"] = deepcopy(target_fill)
                        else:
                            payload["value"] = deepcopy(target_fill)
                        ir = {"plan_items": [{"capability": "proposal.begin", "slots": {
                            "summary": "调整城市数据源", "result_kind": "form_changes", "draft_revision": {
                                "proposal_id": draft["proposalId"], "updates": [{
                                    "action_id": draft["actions"][0]["actionId"], "payload": payload}],
                                "remove_action_ids": []}}}]}
                        schemas = {entry["capability"]: entry["slots_schema"]
                                   for entry in kwargs["allowed_capabilities"]}
                        workflow._shape(ir["plan_items"][0]["slots"], schemas["proposal.begin"])
                        visible = kwargs["input_data"]["host_context"]["capabilities"]["components"]["CascaderSelect"]
                        self.assertEqual(visible["properties"]["options"]["valueSchema"], cascade.OPTION_FILL_SCHEMA)
                        if scenario == "property":
                            for selector in ({"node_id": "existing"}, {"node_label": "城市"}, {"node_name": "city"}):
                                slots = {**selector, "property": "options", "operation": "set", "value": target_fill}
                                workflow._shape(slots, schemas["form.property.change"])
                                direct = workflow._assemble_revision_fills({"plan_items": [{
                                    "capability": "form.property.change", "slots": slots}]},
                                    load_compiler_module("proposal").normalize_host_context(current))
                                self.assertEqual(direct["plan_items"][0]["slots"]["value"], expected)
                        else:
                            workflow._shape({"payload": payload}, schemas["form.convert_component"])
                            direct = workflow._assemble_revision_fills({"plan_items": [{
                                "capability": "form.convert_component", "slots": {"payload": payload}}]},
                                load_compiler_module("proposal").normalize_host_context(current))
                            self.assertEqual(direct["plan_items"][0]["slots"]["payload"]["props"]["options"], expected)
                        invalid = deepcopy(ir)
                        changed = invalid["plan_items"][0]["slots"]["draft_revision"]["updates"][0]["payload"]
                        if scenario == "conversion":
                            changed["props"]["options"] = {"dataSource": []}
                        else:
                            changed["value"] = {"dataSource": []}
                        failure = kwargs["compiler"](invalid, None)
                        self.assertEqual(failure["status"], "failed", failure)
                        self.assertFalse(failure.get("output"))
                    return kwargs["compiler"](ir, None)

                async def save(**kwargs):
                    reference = str(len(snapshots) + 1)
                    snapshots[reference] = deepcopy(kwargs["output"])
                    return {"ref_id": reference, "step_key": kwargs["step_key"], "schema_version": "v1"}

                async def load(**kwargs):
                    return deepcopy(snapshots[kwargs["checkpoint"]["ref_id"]])

                step = SimpleNamespace(inputs="修改上一份城市方案的数据源", context=current, run_id="cascader-revision",
                    native_capability=SimpleNamespace(generate=generate), checkpoint_store=SimpleNamespace(save=save, load=load),
                    clarification=SimpleNamespace(request=AsyncMock(side_effect=AssertionError("不应询问完整静态数据"))))
                for handler in (workflow._plan, workflow._serial_tasks):
                    result = await handler(step, "表单业务域")
                    self.assertEqual(result["status"], "completed", result)
                    step.inputs = result["output"]
                result = await workflow._assemble(step)
                self.assertEqual(result["status"], "completed", result)
                proposal = json.loads("".join(result["output"]["proposalChunks"]))
                self.assertEqual(proposal["status"], "ready", proposal)
                actual, = proposal["actions"]
                self.assertEqual(actual["actionId"], draft["actions"][0]["actionId"])
                self.assertEqual(actual["payload"]["props"]["options"] if scenario == "conversion"
                                 else actual["payload"]["value"], expected)
                self.assertEqual(current, before)
                self.assertEqual(len(calls), 2)
                step.clarification.request.assert_not_awaited()

    def test_plugin_fragment_tree_requires_real_node_and_current_authorization(self):
        from test_capability_profile import host, policy, change, restrict, compile_proposal, property_ir
        workflow = load_compiler_module("component_workflow")
        context = host()
        context["currentSchema"]["fields"][0].update(componentName="CascaderSelect", props={
            "label": "城市", "name": "city", "options": {"dataSource": []}})
        context["nodePolicies"]["existing"] = policy("CascaderSelect")
        original = deepcopy(context)
        normalized = load_compiler_module("proposal").normalize_host_context(context)
        item = workflow._canonical_item({"operation": "property_changes", "component_name": "CascaderSelect",
            "node_id": "existing", "label": "城市", "requirements": "配置静态树", "properties": ["options"],
            "confirmed": []}, normalized, 1)
        menu, _ = workflow._menu(item, ["options"], normalized, 0)
        value = {"dataSource": [{"label": "省", "value": "p", "disabled": False, "children": [
            {"label": "市", "value": "c", "children": [{"label": "区", "value": 0, "disabled": True}]}]}]}
        accepted = workflow._validate_fragment({"plan_items": [change("options", value)]},
            item, ["options"], normalized, 0, menu)
        self.assertEqual(accepted[0]["slots"]["value"], value)
        proposal = compile_proposal(context, property_ir(*accepted))
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        for mutation in ("root_children", "slots_children", "other_capability", "fake_node", "wrong_property",
                         "node_options", "hidden_page", "action", "bad_children", "bad_disabled", "deep", "large"):
            invalid = {"plan_items": [change("options", deepcopy(value))]}
            slots = invalid["plan_items"][0]["slots"]
            tree = slots["value"]["dataSource"]
            if mutation == "root_children":
                invalid["children"] = []
            elif mutation == "slots_children":
                slots["children"] = []
            elif mutation == "other_capability":
                invalid["plan_items"][0]["capability"] = "form.field.define"
            elif mutation == "fake_node":
                slots["node_id"] = "forged"
            elif mutation == "wrong_property":
                slots["property"] = "placeholder"
            elif mutation == "node_options":
                tree[0]["options"] = tree[0].pop("children")
            elif mutation == "hidden_page":
                tree[0]["children"][0].update(componentName="Input", props={"label": "隐藏页面节点"})
            elif mutation == "action":
                tree[0]["action"] = "form.remove_component"
            elif mutation == "bad_children":
                tree[0]["children"] = {}
            elif mutation == "bad_disabled":
                tree[0]["disabled"] = 1
            elif mutation == "deep":
                for _ in range(17):
                    slots["value"]["dataSource"] = [{"label": "层", "value": "n", "children": slots["value"]["dataSource"]}]
            else:
                slots["value"]["dataSource"] = [{"label": "项", "value": str(index)} for index in range(1001)]
            baseline = {}
            with self.subTest(mutation=mutation), self.assertRaises((ValueError, workflow.Rejected)):
                workflow._validate_fragment(invalid, item, ["options"], normalized, 0, menu,
                    repair_baseline=baseline)
            if workflow._native_children_paths(invalid):
                self.assertFalse(baseline)
        for mutation in ("different_type", "denied_node", "denied_property", "locked"):
            denied = deepcopy(context)
            if mutation == "different_type":
                denied["currentSchema"]["fields"][0]["componentName"] = "Input"
                denied["nodePolicies"]["existing"] = policy("Input")
            elif mutation == "denied_node":
                denied["nodePolicies"]["existing"]["canModify"] = False
            elif mutation == "denied_property":
                restrict(denied, {"components": {"CascaderSelect": {"properties": {"options": None}}}})
            else:
                denied["nodePolicies"]["existing"]["lockedProperties"] = ["options"]
            with self.subTest(mutation=mutation):
                proposal = compile_proposal(denied, property_ir(change("options", value)))
                self.assertEqual(proposal["status"], "unsupported", proposal)
                self.assertFalse(proposal.get("actions"))
        self.assertEqual(context, original)

    async def test_native_trace_keeps_each_visible_rejection_without_logging_business_values(self):
        trace = load_compiler_module("generation_trace")
        private = "private-city-token-and-model-reasoning"
        menu = [{"capability": "form.property.change", "slots_schema": {"properties": {
            "value": {"properties": {"dataSource": {"items": {"properties": {
                "label": {}, "value": {}, "children": {"type": "array"}}}}}}}}},
            {"capability": "proposal.no_change", "slots_schema": {"properties": {"summary": {}}}}]
        first = {"code": "INVALID_CASCADER_OPTIONS", "capability": "form.property.change",
            "path": "$.plan_items[0].slots.value.dataSource[0].options", "actual": {"secret": private},
            "expected": "children", "message": private}
        second = {"code": "FORM_COMPONENT_REQUIRED_CHANGE_MISSING", "capability": "proposal.no_change",
            "path": "$.plan_items[0].capability", "message": private}
        for boundary, status in (("plugin_compiler", "failed"), ("native_return", "failed"), ("native_return", "completed")):
            with self.subTest(boundary=boundary, status=status):
                codes = ("INVALID_CASCADER_OPTIONS", "FORM_COMPONENT_REQUIRED_CHANGE_MISSING")
                if boundary == "native_return":
                    codes = ("native_capability_forbidden_field", "native_capability_slots_schema_failed")
                failures = [{"status": "failed", "error_code": "component_workflow_invalid",
                    "diagnostics": [{**deepcopy(item), "code": code}]} for item, code in zip((first, second), codes)]
                compiler = Mock(side_effect=deepcopy(failures))

                async def generate(**kwargs):
                    self.assertNotIn("forbidden_fields", kwargs)
                    if boundary == "plugin_compiler":
                        for capability in ("form.property.change", "proposal.no_change"):
                            result = kwargs["compiler"]({"plan_items": [{"capability": capability, "slots": {}}]}, None)
                        return result
                    return SimpleNamespace(status=status,
                        error_code="native_capability_repair_failed" if status == "failed" else None,
                        diagnostics=[failure["diagnostics"][0] for failure in failures])

                context = SimpleNamespace(run_id="00000000-0000-4000-8000-000000000001",
                    native_capability=SimpleNamespace(generate=generate))

                @trace.traced_step("form_work_process")
                async def invoke(step):
                    result = await trace.traced_generate(step, purpose="component_answer",
                        allowed_capabilities=menu, compiler=compiler, input_data={"private": private})
                    return result if isinstance(result, dict) else vars(result)

                with self.assertLogs(trace.LOGGER, level="INFO") as logged:
                    result = await invoke(context)
                records = [entry for entry in result["diagnostics"] if entry.get("stage") == "validation"]
                self.assertEqual([entry["diagnosticCode"] for entry in records], list(codes))
                self.assertEqual([entry["validationStage"] for entry in records], [boundary, boundary])
                self.assertEqual(records[0]["path"], first["path"])
                self.assertEqual(records[0]["capability"], "form.property.change")
                self.assertEqual(records[0]["actualType"], "object")
                self.assertEqual(records[0]["expected"], "children")
                self.assertEqual(records[1]["capability"], "proposal.no_change")
                if boundary == "plugin_compiler":
                    self.assertEqual([entry["callback"] for entry in records], [1, 2])
                    self.assertEqual(result["diagnostics"][0], failures[-1]["diagnostics"][0])
                else:
                    compiler.assert_not_called()
                    self.assertEqual(result["error_code"], "native_capability_repair_failed" if status == "failed" else None)
                self.assertNotIn(private, json.dumps(records))
                self.assertNotIn(private, "\n".join(logged.output))
                self.assertTrue(all(entry["phase"] == "rejected" for entry in records))
        log_trace = trace._Trace("form_work_process", SimpleNamespace())
        failures = {"diagnostics": [
            {**first, "capability": [private], "path": "$.plan_items[0].slots.value." + private + ".children"},
            {**first, "code": private},
            {**first, "path": "$.plan_items[0].slots.value['" + private + "']"},
        ]}
        trace._trace_rejections(log_trace, failures, menu, boundary="plugin_compiler")
        self.assertEqual([entry["path"] for entry in log_trace.records],
                         ["$.plan_items[0].slots.value", "$.plan_items[0].slots"])
        self.assertNotIn("capability", log_trace.records[0])
        self.assertNotIn(private, json.dumps(log_trace.records))
        for _ in range(trace.MAX_RECORDS):
            trace._trace_rejections(log_trace, {"diagnostics": [first]}, menu, boundary="plugin_compiler")
        log_trace.finish("returned")
        self.assertEqual(len(log_trace.records), trace.MAX_RECORDS)
        self.assertGreater(log_trace.records[-1]["droppedRecords"], 0)
        self.assertIsNone(trace.ACTIVE_TRACE.get())
        compiler = Mock(return_value={"status": "completed", "output": {"accepted": True}})
        forwarding = Mock()

        async def generate(**kwargs):
            forwarding(**kwargs)
            return kwargs["compiler"]({"plan_items": []}, None)

        for forbidden in (None, [], ["children", "action"]):
            context = SimpleNamespace(native_capability=SimpleNamespace(generate=generate))

            async def invoke_forwarding(step):
                return await trace.traced_generate(step, purpose="component_generation", compiler=compiler,
                    allowed_capabilities=menu, forbidden_fields=forbidden)

            for handler in (invoke_forwarding, trace.traced_step("form_work_process")(invoke_forwarding)):
                result = await handler(context)
                self.assertEqual(result["status"], "completed")
                self.assertEqual(result["output"], {"accepted": True})
                self.assertIs(forwarding.call_args.kwargs["forbidden_fields"], forbidden)

    async def test_cascader_repairs_preserve_tree_and_fail_closed(self):
        from test_capability_profile import host, policy, change
        workflow = load_compiler_module("component_workflow")
        builder = Mock()
        workflow.register_component_workflow(builder, domain_rule="表单业务域", deliver=AsyncMock())
        process = next(call.kwargs["handler"] for call in builder.pipeline_step.call_args_list
                       if call.kwargs["key"] == "form_work_process")
        for scenario in ("fragment_repair", "answer", "unrepaired", "no_change"):
            with self.subTest(scenario=scenario):
                class Waiting(Exception):
                    pass

                context, calls, snapshots, requests = host(), [], {}, []
                context["currentSchema"]["fields"][0].update(componentName="CascaderSelect", props={
                    "label": "城市", "name": "city", "options": {"dataSource": []}})
                context["nodePolicies"]["existing"] = policy("CascaderSelect")
                original = deepcopy(context)
                value = {"dataSource": [{"label": "广东省", "value": "guangdong", "children": [
                    {"label": "珠海市", "value": "zhuhai"}]}]}

                async def generate(**kwargs):
                    calls.append(kwargs)
                    self.assertNotIn("forbidden_fields", kwargs)
                    if kwargs["allowed_capabilities"][0]["capability"] == "form.work.plan":
                        return kwargs["compiler"]({"capability": "form.work.plan", "slots": {
                            "summary": "配置城市", "request_intent": "field_change", "mode": "append",
                            "clarification_required": False, "items": [{"operation": "property_changes",
                                "component_name": "CascaderSelect", "node_id": "existing", "label": "城市",
                                "requirements": "广东省下珠海市；使用已确认名称和编码，不替换城市",
                                "properties": ["options", "showSearch"] if scenario == "fragment_repair" else ["options"],
                                "confirmed": []}]}}, None)
                    if scenario == "answer" and "clarification_answer" not in kwargs["input_data"]:
                        return kwargs["compiler"]({"plan_items": [{"capability": "proposal.needs_clarification",
                            "slots": {"summary": "确认省市范围", "question": "是否使用广东省和珠海市？",
                                      "clarification_kind": "other"}}]}, None)
                    if scenario == "no_change":
                        return kwargs["compiler"]({"plan_items": [{"capability": "proposal.no_change",
                            "slots": {"summary": "无需配置"}}]}, None)
                    fill = load_compiler_module("components.definitions.CascaderSelect").option_fill(value)
                    invalid = deepcopy(fill)
                    invalid["entries"][1]["parent"] = 1
                    if scenario == "unrepaired":
                        return kwargs["compiler"]({"plan_items": [change("options", invalid)]}, None)
                    repair = kwargs["input_data"].get("fragment_repair")
                    if repair:
                        self.assertEqual(repair["missingProperties"], ["showSearch"])
                        failure = kwargs["compiler"]({"plan_items": [change("options", invalid), change("showSearch", True)]}, None)
                        self.assertEqual(failure["status"], "failed", failure)
                        return kwargs["compiler"]({"plan_items": [change("showSearch", True)]}, None)
                    if scenario == "answer":
                        self.assertIn("生成当前配置组的可执行能力片段", kwargs["task"])
                        failure = kwargs["compiler"]({"plan_items": [change("options", invalid)]}, None)
                        self.assertEqual(failure["status"], "failed", failure)
                        self.assertEqual(failure["diagnostics"][0]["path"],
                            "$.plan_items[0].slots.value.entries[1].parent")
                        changed = deepcopy(fill)
                        changed["entries"][1]["label"] = "其他城市"
                        failure = kwargs["compiler"]({"plan_items": [change("options", changed)]}, None)
                        self.assertEqual(failure["status"], "failed", failure)
                        self.assertEqual(failure["diagnostics"][0]["code"], "CASCADER_REPAIR_CHANGED")
                    if scenario == "fragment_repair":
                        first = kwargs["compiler"]({"plan_items": [change("options", deepcopy(fill))]}, None)
                        self.assertEqual(first["diagnostics"][0]["code"], "FORM_COMPONENT_FRAGMENT_MISSING")
                        for mutation in ("city", "code", "province", "order", "parent", "remote"):
                            changed = deepcopy(fill)
                            options = changed["entries"]
                            if mutation == "city":
                                options[1]["label"] = "其他城市"
                            elif mutation == "code":
                                options[1]["value"] = "another-code"
                            elif mutation == "province":
                                options[0]["label"] = "其他省"
                            elif mutation == "order":
                                options.reverse()
                            elif mutation == "parent":
                                options[1]["parent"] = None
                            else:
                                options[0]["url"] = "https://example.invalid/cities"
                            rejected = kwargs["compiler"]({"plan_items": [change("options", changed)]}, None)
                            self.assertEqual(rejected["status"], "failed", (mutation, rejected))
                            self.assertFalse(rejected.get("output"))
                        return first
                    return kwargs["compiler"]({"plan_items": [change("options", deepcopy(fill))]}, None)

                async def save(**kwargs):
                    reference = str(len(snapshots) + 1)
                    snapshots[reference] = deepcopy(kwargs["output"])
                    return {"ref_id": reference, "step_key": kwargs["step_key"], "schema_version": "v1"}

                async def load(**kwargs):
                    return deepcopy(snapshots[kwargs["checkpoint"]["ref_id"]])

                async def question(**kwargs):
                    requests.append(deepcopy(kwargs))
                    answer = getattr(step, "resume_metadata", {}).get("clarification_answer")
                    if not answer:
                        raise Waiting()
                    self.assertEqual(kwargs["key"], step.resume_metadata["clarification_key"])
                    step.resume_metadata = {}
                    return answer

                step = SimpleNamespace(inputs="配置广东省下珠海市", context=context, run_id="cascader-repair",
                    native_capability=SimpleNamespace(generate=generate), checkpoint_store=SimpleNamespace(save=save, load=load),
                    clarification=SimpleNamespace(request=question))
                planned = await workflow._plan(step, "表单业务域")
                self.assertEqual(planned["status"], "completed", planned)
                step.inputs = planned["output"]
                if scenario == "answer":
                    with self.assertRaises(Waiting):
                        await process(step)
                    self.assertEqual(len(calls), 2)
                    step.resume_metadata = {"clarification_key": requests[-1]["key"], "clarification_answer": {
                        "kind": "free_text", "text": "确认使用广东省和珠海市"}}
                processed = await process(step)
                self.assertEqual(context, original)
                if scenario == "answer":
                    rejects = [entry for entry in processed["diagnostics"] if entry.get("stage") == "validation"]
                    self.assertEqual([entry["diagnosticCode"] for entry in rejects],
                        ["INVALID_CASCADER_FILL", "CASCADER_REPAIR_CHANGED"])
                    self.assertEqual(rejects[0]["path"], "$.plan_items[0].slots.value.entries[1].parent")
                if scenario == "no_change":
                    self.assertEqual(processed["status"], "failed", processed)
                    self.assertTrue(processed["abort_run"])
                    self.assertEqual(processed["diagnostics"][0]["code"], "FORM_COMPONENT_REQUIRED_CHANGE_MISSING")
                    self.assertEqual(processed["diagnostics"][0]["capability"], "proposal.no_change")
                    self.assertFalse(processed.get("output"))
                    continue
                if scenario == "unrepaired":
                    self.assertEqual(processed["status"], "failed", processed)
                    self.assertEqual(processed["diagnostics"][0]["code"], "INVALID_CASCADER_FILL")
                    self.assertFalse(processed.get("output"))
                    continue
                self.assertEqual(processed["status"], "completed", processed)
                step.inputs = processed["output"]
                assembled = await workflow._assemble(step)
                self.assertEqual(assembled["status"], "completed", assembled)
                proposal = json.loads("".join(assembled["output"]["proposalChunks"]))
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["actions"][0]["payload"]["value"], value)
                self.assertEqual(len(proposal["actions"]), 2 if scenario == "fragment_repair" else 1)
                self.assertEqual(len(calls), 3)

    def test_normalization_preserves_new_host_fields_and_copies_them(self):
        snapshot = self.context()
        snapshot["resolvedProperties"] = {"field-1": {"placeholder": {"value": "", "source": "local"}}}
        snapshot["history"] = {"canUndo": False}
        snapshot["rules"] = {"field-1": [{"id": "rule-1", "type": "length", "value": {"max": 10}}]}
        snapshot["linkages"] = {"field-1": []}
        normalized = self.compiler.normalize_host_context(snapshot)
        self.assertEqual(normalized["rules"], snapshot["rules"])
        self.assertEqual(normalized["linkages"], snapshot["linkages"])
        self.assertEqual(normalized["history"], snapshot["history"])
        self.assertEqual(normalized["resolvedProperties"], snapshot["resolvedProperties"])
        normalized["history"]["canUndo"] = True
        self.assertFalse(snapshot["history"]["canUndo"])


class RelatedFieldIntegrationTests(IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = load_compiler_module("component_workflow")
        cls.related = load_compiler_module("related_fields")
        cls.proposal = load_compiler_module("proposal")
        cls.profile = load_compiler_module("components.definitions._shared.capability_profiles")
        cls.Rejected = load_compiler_module("components.validation").Rejected

    def host(self, component="Input"):
        return {
            "requestId": "related-round", "snapshotScope": "full",
            "target": {"schemaId": "related-form", "revision": "r1"},
            "canvas": {"deviceMode": "pc", "layoutMode": "flow"},
            "currentSchema": {"fields": [
                {"id": "note", "componentName": component, "props": {
                    "label": "申请人姓名", "name": "note", "sourceFieldId": "stored-note",
                }},
                {"id": "applicant", "componentName": "PersonSelect", "props": {"label": "申请人", "name": "applicant"}},
                {"id": "approver", "componentName": "PersonSelect", "props": {"label": "审批人", "name": "approver"}},
            ]},
            "nodePolicies": {"note": {"canRead": True, "canModify": True, "allowedProperties": ["relatedField"]}},
            "capabilities": {"contextVersion": "form_context.v2", "profileRef": self.profile.PROFILE_REF},
            "service_config": {"base_url": "https://business.example.test"},
            "request_token": "test-private-business-token",
        }

    async def planned(self, operation="set", host=None):
        host = host or self.host()
        calls = []

        async def generate(**kwargs):
            calls.append({key: value for key, value in kwargs.items() if key != "compiler"})
            self.assertEqual(kwargs["allowed_capabilities"][0]["capability"], "form.work.plan")
            return kwargs["compiler"]({"capability": "form.work.plan", "slots": {
                "summary": "设置申请人姓名的关联字段", "request_intent": "field_change", "mode": "append",
                "clarification_required": False, "items": [{
                    "operation": "property_changes", "label": "申请人姓名", "component_name": None,
                    "node_id": "note", "requirements": "解除关联" if operation == "clear" else "设置关联字段",
                    "properties": ["选择关联表单字段"], "confirmed": [], "related_field_operation": operation,
                }],
            }}, None)

        step = SimpleNamespace(inputs="解除关联" if operation == "clear" else "设置申请人姓名的关联字段",
            context=host, native_capability=SimpleNamespace(generate=generate), run_id="related-run")
        result = await self.workflow._plan(step, "表单业务域")
        self.assertEqual(result["status"], "completed", result)
        step.inputs = result["output"]
        return step, calls

    async def assemble(self, step):
        result = await self.workflow._assemble(step)
        self.assertEqual(result["status"], "completed", result)
        return json.loads("".join(result["output"]["proposalChunks"]))

    def compile_binding(self, host, operation, value=None, fields=None):
        trusted = self.proposal._TaskHost(self.proposal.normalize_host_context(host))
        trusted.related_metadata = {"note": {key: deepcopy(value[key]) for key in (
            "sourceNodeId", "relatedType", "componentName", "relatedFormId") if key in value} | {
                "fields": fields if fields is not None else [{"id": value["relatedFieldId"], "label": value.get("label", "姓名")}]}} if value else {}
        slots = {"node_id": "note", "property": "relatedField", "operation": operation}
        if value is not None:
            slots["value"] = value
        return self.proposal.compile_form_proposal({"plan_items": [
            {"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "summary": "调整关联"}},
            {"capability": "form.property.change", "slots": slots},
        ]}, trusted)["output"]["form_proposal"]

    async def test_all_registered_related_targets_use_their_own_directory_and_contract(self):
        expected = {"Input", "Input.TextArea", "NumberPicker", "DatePicker", "TimePicker", "RangePicker",
            "SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup", "CascaderSelect", "AreaCascader",
            "Upload", "ImageUpload", "Rating", "Switch", "CustomProgress", "PersonSelect", "DepartmentSelect",
            "AssociateForm", "AssociateDocument", "AssociateProcess"}
        components = load_compiler_module("components")
        self.assertEqual({name for name in components.PROPERTY_COMPONENTS if self.related.supports_component(name)}, expected)
        for component in sorted(expected):
            with self.subTest(component=component):
                step, model_calls = await self.planned(host=self.host(component))
                answers = []

                async def question(**kwargs):
                    answers.append(kwargs["key"])
                    return {"kind": "selected", "selected_option_id": kwargs["options"][0]["id"]}

                post = AsyncMock(return_value=SimpleNamespace(status_code=200,
                    json=lambda: {"data": [{"fieldKey": "source_value", "label": "来源字段"}]}))
                step.http, step.clarification = SimpleNamespace(post=post), SimpleNamespace(request=question)
                for _ in range(12):
                    result = await self.workflow._advance_work(step, "表单业务域")
                    self.assertEqual(result["status"], "completed", result)
                    step.inputs = result["output"]
                    if all(item["status"] == "complete" for item in step.inputs["items"]):
                        break
                proposal = await self.assemble(step)
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(len(proposal["actions"]), 1)
                payload = proposal["actions"][0]["payload"]
                self.assertEqual(payload["componentName"], component)
                self.assertEqual(payload["value"]["componentName"], component)
                self.assertEqual(len(answers), 2)
                self.assertEqual(len(model_calls), 1)
                self.assertEqual(post.await_args.kwargs["json"], {"type": component, "relatedType": "person"})
                self.assertEqual(post.await_count, 1)
                bound = deepcopy(step.context)
                bound["currentSchema"]["fields"][0]["props"]["relatedField"] = payload["value"]
                self.assertEqual(self.compile_binding(bound, "clear")["status"], "ready")
                rebound = {**payload["value"], "sourceNodeId": "approver"}
                changed = self.compile_binding(bound, "set", rebound)
                self.assertEqual(changed["status"], "ready", changed)
                self.assertEqual(changed["actions"][0]["preconditions"]["before"], {
                    "exists": True, "value": payload["value"]})
                wrong = {**payload["value"], "componentName": "Input" if component != "Input" else "NumberPicker"}
                self.assertEqual(self.compile_binding(bound, "set", wrong)["status"], "unsupported")
                bound["nodePolicies"]["note"]["lockedProperties"] = ["relatedField"]
                self.assertEqual(self.compile_binding(bound, "clear")["status"], "unsupported")

    def test_binding_mapping_uses_target_type_and_trusted_associated_form_identity(self):
        host = self.host("AssociateForm")
        host["currentSchema"]["fields"][0]["props"]["associateForm"] = {"formId": " target-form "}
        value = {"sourceNodeId": "applicant", "relatedType": "person", "componentName": "AssociateForm",
                 "relatedFieldId": "source_value", "label": "来源字段"}
        fields = self.related.normalize_fields({"data": [{"fieldKey": "source_value", "label": "来源字段",
            "fieldType": "AssociateForm", "dataFormId": " fallback-form "}]})
        trusted = self.proposal._TaskHost(self.proposal.normalize_host_context(host))
        trusted.related_metadata = {"note": {**self.related._source_identity(value), "fields": fields}}
        for target_id, expected in ((" target-form ", "target-form"), ("", " fallback-form "), (0, "0")):
            trusted["currentSchema"]["fields"][0]["props"]["associateForm"]["formId"] = target_id
            candidate = deepcopy(trusted["currentSchema"])
            node = candidate["fields"][0]
            node["props"]["relatedField"] = value
            self.related.simulate_binding(node, {"exists": True, "value": value}, trusted, candidate)
            entry = candidate["props"]["relatedFields"]["applicant"][0]
            self.assertEqual(entry["componentType"], "AssociateForm")
            self.assertEqual(entry["bindFormId"], expected)
        self.assertEqual(self.compile_binding(host, "set", value, fields)["status"], "ready")
        node = host["currentSchema"]["fields"][0]
        node["props"].update(associateForm={"formId": "nested-form", "id": "nested-id"},
                             associateProcess={"formId": "process-form"}, formId="root-form")
        self.assertEqual(self.related._bind_form_id(node, fields[0]), "root-form")
        del node["props"]["formId"]
        self.assertEqual(self.related._bind_form_id(node, fields[0]), "process-form")
        node["props"]["associateProcess"] = {"formId": ""}
        self.assertEqual(self.related._bind_form_id(node, fields[0]), " fallback-form ")
        for invalid in (False, {}, [], 1.5, 9007199254740992, float("inf")):
            with self.subTest(invalid=invalid):
                node["props"]["formId"] = invalid
                self.assertEqual(self.compile_binding(host, "set", value, fields)["status"], "unsupported")
        for component in ("Input", "NumberPicker", "AssociateProcess", "AssociateDocument"):
            node["componentName"] = component
            self.assertEqual(self.related._bind_form_id(node, fields[0]), " fallback-form ")
            self.assertIsNone(self.related._bind_form_id(node, {"id": "x", "label": "无目标表单"}))
        for component in ("RichText", "Calculate", "CorrespondenceUnit", "CustomDatasourceCascader"):
            self.assertFalse(self.related.supports_component(component))
            self.assertEqual(self.compile_binding(self.host(component), "clear")["status"], "unsupported")

    async def test_two_native_choices_resume_without_repeating_model_or_catalog_read(self):
        class Waiting(Exception):
            pass

        step, model_calls = await self.planned()
        original = deepcopy(step.context["currentSchema"])
        snapshots, requests = {}, []

        async def save(**kwargs):
            reference = str(len(snapshots) + 1)
            snapshots[reference] = deepcopy(kwargs["output"])
            return {"ref_id": reference, "step_key": kwargs["step_key"], "schema_version": "v1"}

        async def load(**kwargs):
            return deepcopy(snapshots[kwargs["checkpoint"]["ref_id"]])

        async def question(**kwargs):
            requests.append(deepcopy(kwargs))
            answer = getattr(step, "resume_metadata", {}).get("clarification_answer")
            if not answer:
                raise Waiting()
            self.assertEqual(kwargs["key"], step.resume_metadata["clarification_key"])
            step.resume_metadata = {}
            return answer

        step.checkpoint_store = SimpleNamespace(save=save, load=load)
        step.clarification = SimpleNamespace(request=question)
        post = AsyncMock(return_value=SimpleNamespace(status_code=200, json=lambda: {
            "code": 200, "data": [{"fieldKey": "person_name", "label": "姓名"}, {"fieldKey": "email", "label": "邮箱"}],
        }))
        step.http = SimpleNamespace(post=post)
        with self.assertRaises(Waiting):
            await self.workflow._serial_tasks(step, "表单业务域")
        self.assertEqual([option["label"] for option in requests[-1]["options"]], ["申请人", "审批人"])
        post.assert_not_awaited()
        step.resume_metadata = {"clarification_key": requests[-1]["key"], "clarification_answer": {
            "kind": "selected", "selected_option_id": requests[-1]["options"][1]["id"],
        }}
        with self.assertRaises(Waiting):
            await self.workflow._serial_tasks(step, "表单业务域")
        self.assertEqual([option["label"] for option in requests[-1]["options"]], ["姓名", "邮箱"])
        self.assertIn("审批人", requests[-1]["question"])
        step.resume_metadata = {"clarification_key": requests[-1]["key"], "clarification_answer": {
            "kind": "selected", "selected_option_id": requests[-1]["options"][0]["id"],
        }}
        result = await self.workflow._serial_tasks(step, "表单业务域")
        self.assertEqual(result["status"], "completed", result)
        step.inputs = result["output"]
        proposal = await self.assemble(step)
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        action = proposal["actions"][0]
        self.assertEqual(action["action"], "form.apply_property_change")
        self.assertEqual(action["payload"]["value"], {
            "sourceNodeId": "approver", "relatedType": "person", "componentName": "Input",
            "relatedFieldId": "person_name", "label": "姓名",
        })
        self.assertEqual(action["preconditions"]["before"], {"exists": False})
        self.assertEqual(proposal["presentation"]["kind"], "shared.form-change-confirm")
        self.assertEqual(step.context["currentSchema"], original)
        self.assertEqual(len(model_calls), 1)
        post.assert_awaited_once_with(
            "https://business.example.test" + self.related.RELATED_FIELD_PATH,
            json={"type": "Input", "relatedType": "person"},
            headers={"Authorization": "test-private-business-token"}, timeout_ms=15000, follow_redirects=False,
        )
        for serialized in (json.dumps(model_calls), json.dumps(snapshots), json.dumps(proposal)):
            self.assertNotIn("test-private-business-token", serialized)
            self.assertNotIn("https://business.example.test", serialized)
        self.assertTrue(all(request["allow_free_text"] is False for request in requests))
        resumed = SimpleNamespace(context=deepcopy(step.context), inputs={
            "resume_component_workflow": deepcopy(step.inputs)}, native_capability=SimpleNamespace(generate=AsyncMock()))
        resumed.context["requestId"] = "new-related-run"
        result = await self.workflow._plan(resumed, "表单业务域")
        self.assertEqual(result["status"], "completed", result)
        item = result["output"]["items"][0]
        self.assertNotIn("relatedFieldSelection", item)
        self.assertNotIn("relatedFieldComplete", item)
        self.assertEqual(item["propertyPlanAnswers"], {})
        self.assertFalse(self.related.metadata(result["output"]))
        self.assertEqual(item["confirmed"][0]["value"], action["payload"]["value"])
        resumed.native_capability.generate.assert_not_awaited()

    async def test_clear_uses_no_questions_or_http_and_explicit_lock_blocks_before_read(self):
        host = self.host()
        host["currentSchema"]["fields"][0]["props"]["relatedField"] = {
            "sourceNodeId": "applicant", "relatedType": "person", "componentName": "Input", "relatedFieldId": "person_name",
        }
        step, _ = await self.planned("clear", host)
        step.clarification = SimpleNamespace(request=AsyncMock(side_effect=AssertionError("unexpected question")))
        step.http = SimpleNamespace(post=AsyncMock(side_effect=AssertionError("unexpected http")))
        for _ in range(6):
            result = await self.workflow._advance_work(step, "表单业务域")
            self.assertEqual(result["status"], "completed", result)
            step.inputs = result["output"]
            if all(item["status"] == "complete" for item in step.inputs["items"]):
                break
        proposal = await self.assemble(step)
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["operation"], "clear")
        self.assertNotIn("value", proposal["actions"][0]["payload"])
        step.context["nodePolicies"]["note"]["lockedProperties"] = ["relatedField"]
        step, _ = await self.planned(host=step.context)
        step.http = SimpleNamespace(post=AsyncMock())
        result = await self.workflow._advance_work(step, "表单业务域")
        self.assertEqual(result["status"], "completed", result)
        self.assertIn("terminalIR", result["output"])
        step.http.post.assert_not_awaited()

    def test_binding_candidate_preserves_unrelated_mappings_and_rejects_old_ambiguity(self):
        host = self.host()
        value = {"sourceNodeId": "approver", "relatedType": "person", "componentName": "Input",
                 "relatedFieldId": "person_name", "label": "姓名"}
        previous = {**value, "sourceNodeId": "applicant"}
        host["currentSchema"]["fields"][0]["props"]["relatedField"] = previous
        old_entry = {"relatedComponentName": "note", "componentType": "Input",
                     "relatedType": "person", "relatedFieldId": "person_name"}
        unrelated = {"relatedComponentName": "other", "legacy": {"preserve": True}}
        host["currentSchema"]["props"] = {"relatedFields": {
            "applicant": [old_entry, unrelated], "approver": unrelated, "empty": [], "unknown": "keep",
        }}
        original, candidate = deepcopy(host["currentSchema"]), deepcopy(host["currentSchema"])
        node = candidate["fields"][0]
        node["props"]["relatedField"] = value
        self.related.simulate_binding(node, {"exists": True, "value": value}, host, candidate)
        root = candidate["props"]["relatedFields"]
        self.assertEqual(root["applicant"], [unrelated])
        self.assertEqual(root["approver"], [unrelated, {**old_entry, "label": "申请人姓名", "formId": "related-form"}])
        self.assertEqual(root["empty"], [])
        self.assertEqual(root["unknown"], "keep")
        self.assertEqual(host["currentSchema"], original)
        result = self.compile_binding(host, "set", value)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0]["preconditions"]["before"], {"exists": True, "value": previous})
        self.assertEqual(result["actions"][0]["payload"]["value"], value)
        del previous["sourceNodeId"]
        self.assertEqual(self.compile_binding(host, "clear")["status"], "ready")
        host["currentSchema"]["props"]["relatedFields"].pop("applicant")
        ambiguous = self.compile_binding(host, "clear")
        self.assertEqual(ambiguous["status"], "unsupported", ambiguous)
        self.assertNotIn("actions", ambiguous)
        host["currentSchema"]["fields"][0]["props"].pop("relatedField")
        host["currentSchema"]["props"]["relatedFields"]["applicant"] = [old_entry]
        self.assertEqual(self.compile_binding(host, "clear")["status"], "ready")
        host["currentSchema"]["props"]["relatedFields"]["approver"] = [{**old_entry, "relatedComponentName": " note "}]
        duplicate = self.compile_binding(host, "clear")
        self.assertEqual(duplicate["status"], "unsupported", duplicate)
        self.assertNotIn("actions", duplicate)
        host["currentSchema"]["props"].pop("relatedFields")
        self.assertEqual(self.compile_binding(host, "clear")["status"], "no_change")
        host["currentSchema"]["props"]["relatedFields"] = None
        self.assertEqual(self.compile_binding(host, "clear")["status"], "unsupported")
        host["currentSchema"]["props"].pop("relatedFields")
        host["currentSchema"]["fields"][0]["props"]["relatedField"] = value
        self.assertEqual(self.compile_binding(host, "set", value)["status"], "ready")
        for invalid_root in (None, False, 0, "unknown", ["unknown"], [{"other": True}, None]):
            invalid_host = deepcopy(host)
            invalid_host["currentSchema"]["props"]["relatedFields"] = {"approver": invalid_root}
            self.assertEqual(self.compile_binding(invalid_host, "set", value)["status"], "unsupported", invalid_root)
        complete = deepcopy(host["currentSchema"])
        self.related.simulate_binding(complete["fields"][0], {"exists": True, "value": value}, host, complete)
        for mode in ({"deviceMode": "pc", "layoutMode": "flow"}, {"deviceMode": "pc", "layoutMode": "grid"},
                     {"deviceMode": "mobile", "layoutMode": "flow"}, {"deviceMode": "mobile", "layoutMode": "grid"}):
            mode_host = deepcopy(host)
            mode_host["currentSchema"] = complete
            mode_host["canvas"] = mode
            expected = "no_change" if mode == {"deviceMode": "pc", "layoutMode": "flow"} else "unsupported"
            self.assertEqual(self.compile_binding(mode_host, "set", value)["status"], expected, mode)
        stale = self.compile_binding(host, "set", {**value, "relatedFieldId": "other", "relatedFormId": "unexpected"})
        self.assertEqual(stale["status"], "unsupported", stale)
        host["currentSchema"]["fields"][2]["props"]["relatedField"] = {
            "sourceNodeId": "applicant", "relatedType": "person", "relatedFieldId": "name"}
        host["currentSchema"]["fields"][1]["props"]["relatedField"] = {
            "sourceNodeId": "approver", "relatedType": "person", "relatedFieldId": "name"}
        cycle = self.compile_binding(host, "set", value)
        self.assertEqual(cycle["status"], "unsupported", cycle)
        self.assertNotIn("actions", cycle)

    def test_sources_use_real_form_identity_and_catalog_keeps_tree_order(self):
        schema = self.host()["currentSchema"]
        schema["fields"].append({"id": "source-form", "componentName": "AssociateForm", "props": {
            "name": "source_form", "label": "关联申请", "associateForm": {"formId": " 001 "}, "formId": "wrong",
        }})
        self.assertEqual(self.related.sources(schema, "note")[-1]["relatedFormId"], "001")
        for invalid in (False, {}, [], " ", 9007199254740992, float("inf")):
            with self.subTest(invalid=invalid):
                schema["fields"][-1]["props"]["associateForm"]["formId"] = invalid
                self.assertNotIn("source-form", [source["sourceNodeId"] for source in self.related.sources(schema, "note")])
        schema["fields"][-1]["props"]["associateForm"]["formId"] = 0
        self.assertEqual(self.related.sources(schema, "note")[-1]["relatedFormId"], "0")
        for system in ({"props": {"isSystem": True}}, {"componentCategory": "system"}, {"semanticType": "system"}):
            schema["fields"].append({"id": "system", "componentName": "PersonSelect",
                "props": {"name": "system_person", **system.get("props", {})},
                **{key: value for key, value in system.items() if key != "props"}})
            self.assertNotIn("system", [source["sourceNodeId"] for source in self.related.sources(schema, "note")])
            schema["fields"].pop()
        schema["fields"].append({"id": "sub", "componentName": "CustomSubForm", "props": {}, "children": [
            {"id": "inside", "componentName": "PersonSelect", "props": {"name": "inside", "label": "子表单人员"}},
        ]})
        self.assertNotIn("inside", [source["sourceNodeId"] for source in self.related.sources(schema, "note")])
        for duplicate in ({"id": " note ", "props": {"name": "other"}},
                          {"id": "other", "props": {"name": " note "}}):
            with self.subTest(duplicate=duplicate):
                invalid = deepcopy(schema)
                invalid["fields"][-1]["children"].append({"componentName": "Input", **duplicate})
                with self.assertRaises(self.Rejected):
                    self.related.sources(invalid, "note")
        self.assertEqual(self.related.normalize_fields({"data": [{"title": "基本信息", "children": [
            {"fieldKey": "01", "id": "row-id", "label": {"zh_CN": "姓名"}, "title": "不优先", "disabled": True},
            {"fieldKey": 0, "title": "工号", "selectable": False},
            {"fieldKey": "parent", "fieldTitle": "部门", "children": [{"fieldKey": "code", "name": "编号"}]},
        ]}], "total": 1}), [
            {"id": "01", "label": "基本信息 / 姓名"}, {"id": "0", "label": "基本信息 / 工号"},
            {"id": "parent", "label": "基本信息 / 部门"}, {"id": "code", "label": "基本信息 / 部门 / 编号"},
        ])

    def test_untrusted_catalog_input_and_out_of_scope_operations_cannot_compile(self):
        host = self.host()
        value = {"sourceNodeId": "applicant", "relatedType": "person", "componentName": "Input",
                 "relatedFieldId": "person_name", "label": "姓名"}
        host["relatedFieldMetadata"] = {"note": {"sourceNodeId": "applicant", "relatedType": "person",
            "componentName": "Input", "fields": [{"id": "person_name", "label": "姓名"}]}}
        for operation in ("set", "copy", "reset", "unset"):
            slots = {"node_id": "note", "property": "relatedField", "operation": operation}
            if operation == "set":
                slots["value"] = value
            elif operation == "copy":
                slots["source_node_id"] = "note"
            result = self.proposal.compile_form_proposal({"plan_items": [
                {"capability": "proposal.begin", "slots": {"summary": "关联字段", "result_kind": "property_changes"}},
                {"capability": "form.property.change", "slots": slots},
            ]}, host)["output"]["form_proposal"]
            self.assertEqual(result["status"], "unsupported", result)
            self.assertFalse(result.get("actions"), result)

    def test_directory_rejects_incomplete_ambiguous_or_invalid_candidates(self):
        for payload in (
            {"code": 403, "data": []}, {"code": False, "data": []}, {"code": "OK", "data": []},
            {"data": [], "hasMore": True}, {"data": [], "hasNext": True},
            {"data": [], "complete": False}, {"data": [], "nextCursor": "next"},
            {"data": [], "nextCursor": 0}, {"data": [], "nextCursor": False},
            {"data": [], "nextCursor": []}, {"data": [], "nextCursor": {}},
            {"data": {"list": [], "hasNext": True}},
            {"data": {"data": {"list": [], "total": 1}}},
            {"data": {"data": {"items": []}}}, {"data": {"data": {"data": []}}},
            {"data": [{"fieldKey": "x", "label": "甲"}], "total": 2},
            {"data": [{"fieldKey": "x", "label": "甲"}], "total": 0},
            {"data": [], "total": "0"}, {"data": [], "total": -1},
            {"data": [{"fieldKey": "x", "children": None}]},
            {"data": [{"fieldKey": False, "id": "cannot-fallback"}]},
            {"data": [{"fieldKey": "", "id": "cannot-fallback"}]},
            {"data": [{"fieldKey": 1.5}]}, {"data": [{"fieldKey": 9007199254740992}]},
            {"data": [], "total": float("inf")}, {"data": [], "total": True},
            {"data": [{"label": "没有字段身份"}]},
            {"data": [{"fieldKey": "x", "label": "甲"}, {"fieldKey": "x", "label": "乙"}]},
        ):
            with self.subTest(payload=payload), self.assertRaises(self.Rejected):
                self.related.normalize_fields(payload)
        for value in ("", " ", False, {}, [], 1.5, 9007199254740992, float("inf"), "x" * 201):
            with self.subTest(dataFormId=value), self.assertRaises(self.Rejected):
                self.related.normalize_fields({"data": [{"fieldKey": "x", "dataFormId": value}]})
        for field_type in (False, True, {}, [], "", None):
            field = self.related.normalize_fields({"data": [{"fieldKey": "x", "fieldType": field_type,
                "type": "AssociateForm", "dataFormId": None}]})[0]
            self.assertEqual(field, {"id": "x", "label": "x", **({"fieldType": "AssociateForm"}
                if field_type is None else {})})
        self.assertEqual(self.related.normalize_fields({"data": [{"fieldKey": "x", "type": "AssociateForm",
            "dataFormId": " 001 "}, {"fieldKey": "n", "fieldType": 3, "dataFormId": 0}]}), [
                {"id": "x", "label": "x", "fieldType": "AssociateForm", "dataFormId": " 001 "},
                {"id": "n", "label": "n", "fieldType": "3", "dataFormId": "0"}])
        expected = [{"id": "1", "label": "真实字段"}, {"id": "02", "label": "另一个字段"}]
        fields = [{"id": 1.0, "label": "真实字段"}, {"id": "02", "label": "另一个字段"}]
        for payload in (fields, {"data": fields, "list": []}, {"data": None, "list": fields},
                        {"list": fields, "records": []}, {"records": fields}, {"items": fields},
                        {"data": {"list": fields, "items": [], "data": []}},
                        {"data": {"records": fields}}, {"data": {"items": fields}},
                        {"data": {"data": fields}}, {"data": {"data": {"list": fields}}},
                        {"data": {"data": {"records": fields}}}):
            with self.subTest(payload=payload):
                self.assertEqual(self.related.normalize_fields(payload), expected)
        for cursor in (None, ""):
            self.assertEqual(self.related.normalize_fields({"data": fields, "total": 2, "nextCursor": cursor}), expected)
