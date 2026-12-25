"""Exercise property output through the production compiler and event handler."""

from copy import deepcopy
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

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
