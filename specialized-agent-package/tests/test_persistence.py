"""Backend field bindings are the sole evidence of persisted field state."""
from copy import deepcopy
import unittest

from compiler_package import load_compiler_module
from test_properties import host, change, run

PERSISTENCE = load_compiler_module("persistence")


class FieldBindingTests(unittest.TestCase):
    def test_missing_or_empty_backend_binding_is_unbound_without_flags(self):
        for props in ({}, {"sourceFieldId": None}, {"sourceFieldId": ""},
                      {"sourceFieldId": " \t"}, {"sourceFieldId": 0}, {"sourceFieldId": 0.0}):
            with self.subTest(props=props):
                node = {"id": "a", "props": props}
                self.assertEqual(PERSISTENCE.binding_state(node, {}), "unbound")
                PERSISTENCE.require_replaceable(node, {})

    def test_valid_backend_binding_is_persisted_without_flags(self):
        for value in ("backend-id", " backend-id ", "0", 1, -2, 1.5):
            with self.subTest(value=value):
                node = {"id": "a", "props": {"sourceFieldId": value}}
                self.assertEqual(PERSISTENCE.binding_state(node, {}), "persisted")
                with self.assertRaises(PERSISTENCE.CapabilityUnavailable) as error:
                    PERSISTENCE.require_replaceable(node, {})
                self.assertEqual(error.exception.code, "PERSISTED_FIELD_REPLACEMENT_FORBIDDEN")

    def test_invalid_backend_binding_does_not_authorize_storage_writes(self):
        for value in (True, False, [], {}, ["id"], float("inf"), float("nan")):
            with self.subTest(value=value):
                node = {"id": "a", "props": {"sourceFieldId": value}}
                self.assertEqual(PERSISTENCE.binding_state(node, {}), "unknown")
                with self.assertRaises(PERSISTENCE.CapabilityUnavailable) as error:
                    PERSISTENCE.require_replaceable(node, {})
                self.assertEqual(error.exception.code, "FIELD_BINDING_UNKNOWN")

    def test_legacy_flags_and_other_binding_locations_are_ignored(self):
        flags = {"saved": True, "isSaved": True, "persisted": True, "disabledName": True,
                 "sourceFieldId": "not-the-backend-prop", "bindingState": "persisted"}
        node = {"id": "a", **flags, "meta": dict(flags),
                "props": {key: value for key, value in flags.items() if key != "sourceFieldId"}}
        context = {"nodePolicies": {"a": dict(flags)},
                   "capabilities": {"nodePolicies": {"a": dict(flags)}}}
        before = deepcopy((node, context))
        self.assertEqual(PERSISTENCE.binding_state(node, context), "unbound")
        PERSISTENCE.require_replaceable(node, context)
        self.assertEqual((node, context), before)
        node["props"]["sourceFieldId"] = "backend-id"
        for source in (node, node["props"], node["meta"], context["nodePolicies"]["a"]):
            source.update(saved=False, isSaved=False, persisted=False, disabledName=False,
                          bindingState="unbound")
        self.assertEqual(PERSISTENCE.binding_state(node, context), "persisted")

    def test_saved_property_locks_use_binding_without_saved_flags(self):
        context = host("NumberPicker")
        policy = context["nodePolicies"]["a"]
        policy.pop("saved")
        policy.pop("disabledName")
        result = run([change("precision", 2)], context)
        self.assertEqual(result["status"], "ready", result)
        context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "backend-number"
        policy.update(saved=False, disabledName=False, bindingState="unbound")
        before = deepcopy(context)
        result = run([change("precision", 2)], context)
        self.assertEqual(result["status"], "unsupported", result)
        self.assertEqual(result["diagnostics"][0]["code"], "SAVED_PROPERTY_LOCKED", result)
        self.assertEqual(context, before)
        self.assertEqual(run([change("label", "金额")], context)["status"], "ready")

    def test_legacy_saved_flags_do_not_lock_unbound_storage_properties(self):
        context = host("NumberPicker")
        node = context["currentSchema"]["fields"][0]
        flags = {"saved": True, "isSaved": True, "persisted": True, "disabledName": True}
        node.update(flags)
        node["props"].update(flags)
        node["meta"] = dict(flags)
        context["nodePolicies"]["a"].update(flags, bindingState="persisted")
        result = run([change("precision", 2)], context)
        self.assertEqual(result["status"], "ready", result)

    def test_explicit_permissions_still_reject_without_binding(self):
        for policy in ({"writable": False}, {"system": True},
                       {"allowedProperties": []}, {"lockedProperties": ["precision"]},
                       {"readOnlyProperties": ["precision"]}):
            with self.subTest(policy=policy):
                context = host("NumberPicker")
                context["nodePolicies"]["a"].update(policy)
                result = run([change("precision", 2)], context)
                self.assertEqual(result["status"], "unsupported", result)
                self.assertNotIn("actions", result)

    def test_raw_storage_writes_use_same_binding_and_never_change_identity(self):
        node = {"id": "a", "componentName": "NumberPicker", "props": {}}
        PERSISTENCE.validate_storage_write(node, {"precision": 2}, {})
        node["props"]["sourceFieldId"] = "backend-id"
        with self.assertRaises(PERSISTENCE.CapabilityUnavailable) as error:
            PERSISTENCE.validate_storage_write(node, {"precision": 2}, {})
        self.assertEqual(error.exception.code, "SAVED_PROPERTY_LOCKED")
        for changes in ({"sourceFieldId": None}, {"saved": False}, {"name": "renamed"}):
            with self.subTest(changes=changes):
                with self.assertRaises(PERSISTENCE.CapabilityUnavailable) as error:
                    PERSISTENCE.validate_storage_write(node, changes, {})
                self.assertEqual(error.exception.code, "FORBIDDEN_PROPERTY")
