"""Deep catalog schema metadata must not increase executable data budgets."""
import unittest
from copy import deepcopy

from test_properties import change, host, run


def nested(value, count):
    for _ in range(count):
        value = {"child": value}
    return value


class CatalogSchemaDepthTests(unittest.TestCase):
    def test_unrolled_tree_schema_does_not_block_unrelated_property(self):
        context = host()
        schema = {"type": "string"}
        for _ in range(16):
            schema = {"type": "object", "properties": {"children": {"type": "array", "items": schema}}, "additionalProperties": False}
        from compact_context_fixtures import compact_fixture_context
        from compiler_package import load_compiler_module
        compiler = load_compiler_module("properties")
        context["capabilities"]["components"]["Unused"] = {"properties": {"tree": {
            "operations": ["set"], "handlerId": "tree.test-only", "valueSchema": {"type": "string"},
        }}}
        with compact_fixture_context(context, compiler.__package__) as wire:
            contract = load_compiler_module("context_contract")
            ref = contract.COMPONENT_DEFINITIONS["Unused"]["tree"]
            contract.DEFINITIONS[ref]["valueSchema"] = schema
            self.assertNotIn("valueSchema", str(wire["capabilities"]["components"]))
            result = compiler.compile_property_request([
                {"capability": "proposal.begin", "slots": {"result_kind": "property_changes"}},
                change("label", "新标题"),
            ], wire, {})
        self.assertEqual(result["status"], "ready", result)

    def test_metadata_budget_is_bounded_and_json_safe(self):
        for value in (nested({}, 129), {"__proto__": {}}, {"minimum": float("inf")}):
            context = host()
            context["capabilities"]["components"]["Unused"] = {"properties": {"tree": {"valueSchema": value}}}
            result = run([change("label", "新标题")], context)
            self.assertEqual(result["diagnostics"][0]["code"], "INVALID_INPUT")

    def test_data_and_non_schema_catalog_values_keep_original_budget(self):
        for location in ("snapshot", "catalog-default", "nested-fake-schema", "property-catalog-default", "property-catalog-node", "input"):
            context = host()
            item = change("label", "新标题")
            if location == "snapshot":
                context["currentSchema"]["fields"][0]["props"]["opaque"] = nested({}, 31)
            elif location == "catalog-default":
                context["capabilities"]["components"]["Input"]["properties"]["label"]["default"] = nested({}, 31)
            elif location == "property-catalog-default":
                context["capabilities"]["propertyCatalog"] = {"components": {"Input": {"properties": {"label": {"default": nested({}, 31)}}}}}
            elif location == "property-catalog-node":
                context["capabilities"]["propertyCatalog"] = {"nodes": {"a": {"valueSchema": nested({}, 31)}}}
            elif location == "nested-fake-schema":
                context["capabilities"]["components"]["Input"]["properties"]["label"]["default"] = {"schema": nested({}, 31)}
            else:
                item["slots"]["value"] = nested({}, 31)
            result = run([item], context)
            self.assertEqual(result["diagnostics"][0]["code"], "INVALID_INPUT", location)
