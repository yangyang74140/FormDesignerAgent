"""Attribute JSON-budget failures without exposing business values or dynamic keys."""
from copy import deepcopy
import json
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_catalog_schema_depth import nested
from test_form_field_list import assert_non_executable
from test_properties import change, host, run

PROPERTIES = load_compiler_module("properties")
PROPOSAL = load_compiler_module("proposal")


class PropertyInputDiagnosticTests(unittest.TestCase):
    def diagnostic(self, result, source, reason, path):
        self.assertEqual(result["status"], "unsupported", result)
        assert_non_executable(self, result)
        diagnostic = result["diagnostics"][0]
        self.assertEqual(diagnostic["code"], "INVALID_INPUT")
        self.assertEqual(diagnostic.get("source"), source, diagnostic)
        self.assertEqual(diagnostic.get("reason"), reason, diagnostic)
        self.assertEqual(diagnostic.get("path"), path, diagnostic)
        self.assertEqual(diagnostic.get("diagnosticVersion"), "property-json.v1")
        self.assertEqual(result["summary"], diagnostic["message"])
        self.assertIn(path, diagnostic["message"])
        self.assertIn("属性请求" if source == "property_request" else "宿主上下文", diagnostic["message"])
        return diagnostic

    def test_request_nonfinite_number_is_not_reported_as_missing_context(self):
        for value in (float("inf"), float("-inf"), float("nan")):
            with self.subTest(value=value):
                result = run([change("defaultValue", value)])
                diagnostic = self.diagnostic(result, "property_request", "non_finite_number", "$[1].slots.value")
                self.assertEqual(diagnostic["actualType"], "number")
                self.assertIn("不表示宿主快照缺失", diagnostic["message"])

    def test_context_nonfinite_number_has_its_own_path(self):
        context = host()
        context["currentSchema"]["fields"][0]["props"]["defaultValue"] = float("nan")
        result = run([change()], context)
        diagnostic = self.diagnostic(result, "host_context", "non_finite_number", "$.currentSchema.fields[0].props.defaultValue")
        self.assertEqual(diagnostic["actualType"], "number")

    def test_request_overflow_keeps_array_index_and_count(self):
        result = run([change("options", ["secret"] * 1001)])
        diagnostic = self.diagnostic(result, "property_request", "max_items_exceeded", "$[1].slots.value")
        self.assertEqual((diagnostic["count"], diagnostic["limit"]), (1001, 1000))
        self.assertEqual(diagnostic["actualType"], "array")
        self.assertNotIn("secret", json.dumps(result))

    def test_context_object_overflow_does_not_dump_keys(self):
        context = host()
        context["currentSchema"]["props"] = {f"private-{index}": index for index in range(1001)}
        result = run([change()], context)
        diagnostic = self.diagnostic(result, "host_context", "max_items_exceeded", "$.currentSchema.props")
        self.assertEqual((diagnostic["count"], diagnostic["limit"]), (1001, 1000))
        self.assertEqual(diagnostic["actualType"], "object")
        self.assertNotIn("private-", json.dumps(result))

    def test_forbidden_and_nonstring_keys_are_redacted(self):
        for key, reason in (("__proto__", "forbidden_key"), ("prototype", "forbidden_key"),
                            ("constructor", "forbidden_key"), (37, "non_string_key")):
            with self.subTest(key=key):
                result = run([change("options", {key: "PRIVATE_VALUE"})])
                self.diagnostic(result, "property_request", reason, "$[1].slots.value.<key#1>")
                self.assertNotIn(str(key), json.dumps(result))
                self.assertNotIn("PRIVATE_VALUE", json.dumps(result))

    def test_arbitrary_business_keys_and_custom_types_are_not_serialized(self):
        class PrivateBusinessType:
            def __repr__(self):
                raise AssertionError("Diagnostics must not stringify data")

        context = host()
        context["resolvedProperties"] = {"PRIVATE_NODE": {"defaultValue": {"stored": {"value": PrivateBusinessType()}}}}
        result = run([change()], context)
        diagnostic = self.diagnostic(result, "host_context", "unsupported_type",
                                     "$.resolvedProperties.<key#1>.defaultValue.stored.value")
        self.assertEqual(diagnostic["actualType"], "non_json")
        self.assertNotIn("PRIVATE_NODE", json.dumps(result))
        self.assertNotIn("PrivateBusinessType", json.dumps(result))

    def test_depth_failure_is_bounded_and_does_not_echo_unknown_keys(self):
        result = run([change("defaultValue", nested({}, 31))])
        diagnostic = result["diagnostics"][0]
        self.diagnostic(result, "property_request", "max_depth_exceeded", diagnostic.get("path"))
        self.assertEqual((diagnostic["depth"], diagnostic["limit"]), (31, 30))
        self.assertNotIn("child", diagnostic["path"])
        self.assertLess(len(diagnostic["message"]), 1500)

    def test_full_catalog_schemas_have_no_extended_network_budget(self):
        for catalog_key in ("components", "componentCatalog", "componentCapabilities"):
            for schema_key in ("schema", "valueSchema"):
                context = host()
                definition = {"properties": {"options": {schema_key: nested({}, 129)}}}
                context["capabilities"][catalog_key] = {"Unused": definition}
                result = run([change()], context)
                diagnostic = result["diagnostics"][0]
                self.diagnostic(result, "host_context", "max_depth_exceeded", diagnostic.get("path"))
                self.assertEqual((diagnostic["depth"], diagnostic["limit"]), (31, 30))
                self.assertIn(schema_key, diagnostic["path"])
                self.assertNotIn("Unused", diagnostic["path"])

    def test_catalog_alias_create_schema_and_fake_schema_keep_their_budgets(self):
        context = host()
        context["capabilities"]["propertyCatalog"] = {"components": {
            "Input": {"create": {"properties": {"options": {"valueSchema": nested({}, 129)}}}},
        }}
        result = run([change()], context)
        diagnostic = result["diagnostics"][0]
        self.diagnostic(result, "host_context", "max_depth_exceeded", diagnostic.get("path"))
        self.assertEqual(diagnostic["limit"], 30)
        context = host()
        context["currentSchema"]["fields"][0]["props"]["schema"] = nested({}, 31)
        result = run([change()], context)
        diagnostic = result["diagnostics"][0]
        self.diagnostic(result, "host_context", "max_depth_exceeded", diagnostic.get("path"))
        self.assertEqual(diagnostic["limit"], 30)

    def test_root_container_mismatches_are_explicit(self):
        for items, context, source, expected in (({}, host(), "property_request", "array"),
                                                 ([], [], "host_context", "object")):
            result = PROPERTIES.compile_property_request(items, context, {})
            diagnostic = self.diagnostic(result, source, "invalid_root_type", "$")
            self.assertEqual(diagnostic["expectedType"], expected)

    def test_first_failure_is_deterministic_and_does_not_mutate_inputs(self):
        context = host()
        context["currentSchema"]["fields"][0]["props"]["defaultValue"] = float("inf")
        item = change("options", {"constructor": "PRIVATE"})
        original = deepcopy((item, context))
        first = run([item], context)
        self.diagnostic(first, "property_request", "forbidden_key", "$[1].slots.value.<key#1>")
        self.assertEqual(first, run([item], context))
        self.assertEqual((item, context), original)

    def test_public_compiler_preserves_safe_diagnostic_and_target(self):
        context = host()
        result = PROPOSAL.compile_form_proposal({"plan_items": [
            {"capability": "proposal.begin", "slots": {"result_kind": "property_changes"}},
            change("options", {"constructor": "PRIVATE"}),
        ]}, context)["output"]["form_proposal"]
        self.diagnostic(result, "property_request", "forbidden_key", "$[1].slots.value.<key#1>")
        self.assertEqual(result["target"]["schemaId"], "form")
        self.assertNotIn("PRIVATE", json.dumps(result))
