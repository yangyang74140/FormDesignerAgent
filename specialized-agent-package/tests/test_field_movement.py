"""Field movement compiles against real identities without changing the live snapshot."""
from copy import deepcopy
from types import SimpleNamespace
import unittest

from compiler_package import load_fixture_compiler_module
from test_existing_canvas import saved_context

compiler = load_fixture_compiler_module("proposal")


def movement_context():
    context = saved_context()
    context["nodePolicies"] = {node["id"]: {"canMove": True, "canModify": True}
                               for node in context["currentSchema"]["fields"]}
    return context


def movement_ir(context, target=None):
    return {"plan_items": [
        {"capability": "proposal.begin", "slots": {
            "summary": "准备将姓名移到指定位置，尚未应用。", "result_kind": "form_actions", "mode": "append"}},
        {"capability": "form.move_component", "slots": {"payload": {
            "nodeId": context["currentSchema"]["fields"][0]["id"],
            "target": {"kind": "root"} if target is None else target}}},
    ]}


def compile_movement(context, ir=None):
    return compiler.compile_form_proposal(ir or movement_ir(context), SimpleNamespace(context=context))["output"]["form_proposal"]


class FieldMovementTests(unittest.TestCase):
    def test_explicit_node_move_permission_is_required(self):
        context = movement_context()
        source = context["currentSchema"]["fields"][0]["id"]
        context["nodePolicies"][source]["canMove"] = False
        proposal = compile_movement(context)
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)
        self.assertEqual(proposal["diagnostics"][0]["code"], "FIELD_MOVE_FORBIDDEN")

    def test_saved_field_move_binds_business_anchor_and_preserves_snapshot(self):
        context = movement_context()
        source = context["currentSchema"]["fields"][0]
        source["props"]["sourceFieldId"] = "stored-name"
        original = deepcopy(context)
        for position in ("before", "after"):
            with self.subTest(position=position):
                proposal = compile_movement(context, movement_ir(context, {
                    "kind": "relative", "anchorLabel": "班级", "position": position}))
                self.assertEqual(proposal["status"], "ready", proposal)
                action, = proposal["actions"]
                self.assertEqual(action["payload"], {"nodeId": source["id"], "target": {
                    "kind": "relative", "anchorNodeId": context["currentSchema"]["fields"][4]["id"],
                    "position": position}})
                position_text = "之前" if position == "before" else "之后"
                self.assertEqual(proposal["summary"], f"将“姓名”移动到“班级”{position_text}。")
                self.assertEqual(context, original)

    def test_batch_summary_uses_final_positions_without_reordering_actions(self):
        context = movement_context()
        fields = context["currentSchema"]["fields"]
        original = deepcopy(context)
        end = {"kind": "root"}
        before = {"kind": "relative", "anchorLabel": "班级", "position": "before"}
        after = {**before, "position": "after"}
        index = {"kind": "root", "index": 2}
        for first, second, expected in (
            (end, end, "将“姓名”、“学号”依次移动到表单最后。"),
            (before, before, "将“姓名”、“学号”依次移动到“班级”之前。"),
            (after, after, "将“学号”、“姓名”依次移动到“班级”之后。"),
            (end, before, "将“学号”移动到“班级”之前，“姓名”移动到表单最后。"),
            (index, index, "将“姓名”、“学号”依次移动到表单第2至第3位。"),
        ):
            with self.subTest(first=first, second=second):
                ir = movement_ir(context, first)
                ir["plan_items"].append({"capability": "form.move_component", "slots": {"payload": {
                    "nodeId": fields[1]["id"], "target": second}}})
                proposal = compile_movement(context, ir)
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual([a["payload"]["nodeId"] for a in proposal["actions"]], [f["id"] for f in fields[:2]])
                self.assertEqual(proposal["summary"], expected)
                self.assertEqual(context, original)

    def test_move_to_end_is_not_grouped_across_a_later_insertion(self):
        context = movement_context()
        fields = context["currentSchema"]["fields"]
        ir = movement_ir(context)
        ir["plan_items"].extend([
            {"capability": "form.move_component", "slots": {"payload": {
                "nodeId": fields[1]["id"], "target": {"kind": "root"}}}},
            {"capability": "form.move_component", "slots": {"payload": {
                "nodeId": fields[2]["id"], "target": {
                    "kind": "relative", "anchorNodeId": fields[1]["id"], "position": "before"}}}},
        ])
        proposal = compile_movement(context, ir)
        self.assertEqual(proposal["summary"],
                         "将“姓名”移动到表单第5个位置，“性别”移动到“学号”之前，“学号”移动到表单最后。")

    def test_later_anchor_move_does_not_leave_a_stale_relative_destination(self):
        context = movement_context()
        anchor = context["currentSchema"]["fields"][4]["id"]
        ir = movement_ir(context, {"kind": "relative", "anchorNodeId": anchor, "position": "after"})
        ir["plan_items"].append({"capability": "form.move_component", "slots": {"payload": {
            "nodeId": anchor, "target": {"kind": "root"}}}})
        proposal = compile_movement(context, ir)
        self.assertEqual(proposal["summary"], "将“姓名”移动到表单第4个位置，“班级”移动到表单最后。")

    def test_movement_rejects_non_pc_top_level_fields_and_unregistered_target_keys(self):
        for scenario in ("mobile", "container", "helper", "implicit_helper", "system", "nested", "unknown_target", "null_index", "missing_permission", "modify_forbidden"):
            with self.subTest(scenario=scenario):
                context = movement_context()
                source = context["currentSchema"]["fields"][0]
                ir = movement_ir(context)
                if scenario == "mobile":
                    context["canvas"]["deviceMode"] = "mobile"
                elif scenario == "container":
                    source["children"] = []
                elif scenario == "helper":
                    source["componentCategory"] = "helper"
                elif scenario == "implicit_helper":
                    source["componentName"] = "CustomButton"
                elif scenario == "system":
                    source["props"]["isSystem"] = True
                elif scenario == "nested":
                    context["currentSchema"]["fields"] = [{"id": "container", "componentName": "Container",
                        "props": {}, "children": [source]}]
                elif scenario == "unknown_target":
                    ir["plan_items"][1]["slots"]["payload"]["target"]["containerId"] = "other"
                elif scenario == "null_index":
                    ir["plan_items"][1]["slots"]["payload"]["target"]["index"] = None
                elif scenario == "modify_forbidden":
                    context["nodePolicies"][source["id"]]["canModify"] = False
                else:
                    context["nodePolicies"][source["id"]].pop("canMove")
                proposal = compile_movement(context, ir)
                self.assertEqual(proposal["status"], "unsupported", proposal)
                self.assertNotIn("actions", proposal)

    def test_form_end_includes_trailing_helpers_and_new_field_is_only_an_addition(self):
        from test_capability_profile import host, begin
        context = host()
        context["currentSchema"]["fields"].append({"id": "button", "componentName": "CustomButton", "componentCategory": "helper",
            "props": {"label": "提交"}})
        context["nodePolicies"]["existing"]["canMove"] = True
        moved = compile_movement(context, {"plan_items": [begin("form_actions", mode="append"),
            {"capability": "form.move_component", "slots": {"payload": {"nodeId": "existing", "target": {"kind": "root"}}}}]})
        self.assertEqual(moved["status"], "ready", moved)
        self.assertEqual(moved["summary"], "将“原姓名”移动到表单最后。")
        self.assertEqual(moved["actions"][0]["payload"]["target"], {"kind": "root"})
        added = compile_movement(context, {"plan_items": [begin("form_fields", mode="append", target={"kind": "root"}),
            {"capability": "form.field.define", "slots": {"client_ref": "new_name", "component_name": "Input", "label": "新姓名", "name": "new_name"}}]})
        self.assertEqual(added["status"], "ready", added)
        self.assertEqual([action["action"] for action in added["actions"]], ["form.add_component"])
        self.assertEqual(added["actions"][0]["payload"]["target"], {"kind": "root", "index": 2})
        self.assertEqual([field["id"] for field in context["currentSchema"]["fields"]], ["existing", "button"])

    def test_move_can_be_confirmed_together_with_title_change_without_rebuilding(self):
        from test_capability_profile import host, change, begin
        real = host()
        real["currentSchema"]["fields"].append({"id": "phone", "componentName": "Input", "props": {"label": "电话", "name": "phone"}})
        real["nodePolicies"]["existing"].update(canMove=True)
        result = compile_movement(real, {"plan_items": [begin("form_changes", mode="append"),
            {"capability": "form.move_component", "slots": {"payload": {"nodeId": "existing", "target": {"kind": "root"}}}},
            change("label", "学生姓名")]})
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual([action["action"] for action in result["actions"]], ["form.move_component", "form.apply_property_change"])
        self.assertEqual(real["currentSchema"]["fields"][0]["props"]["label"], "原姓名")

    def test_already_positioned_field_returns_no_change_without_actions(self):
        context = movement_context()
        following = context["currentSchema"]["fields"][1]["id"]
        for target in ({"kind": "root", "index": 0},
                       {"kind": "relative", "anchorNodeId": following, "position": "before"},
                       {"kind": "relative", "anchorNodeId": context["currentSchema"]["fields"][0]["id"], "position": "after"}):
            with self.subTest(target=target):
                proposal = compile_movement(context, movement_ir(context, target))
                self.assertEqual(proposal["status"], "no_change", proposal)
                self.assertNotIn("actions", proposal)
                self.assertIn("无需移动", proposal["summary"])

    def test_missing_or_ambiguous_anchor_requires_business_clarification(self):
        for label in ("不存在", "学号"):
            with self.subTest(label=label):
                context = movement_context()
                if label == "学号":
                    context["currentSchema"]["fields"][2]["props"]["label"] = "学号"
                proposal = compile_movement(context, movement_ir(context, {
                    "kind": "relative", "anchorLabel": label, "position": "after"}))
                self.assertEqual(proposal["status"], "needs_clarification", proposal)
                self.assertNotIn("actions", proposal)
                self.assertIn("目标字段", proposal["question"])
