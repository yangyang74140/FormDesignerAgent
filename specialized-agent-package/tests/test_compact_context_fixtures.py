"""The intrinsic-fixture adapter must not become a network compatibility path."""
import asyncio
from copy import deepcopy
import unittest

from compact_context_fixtures import compact_fixture_context
from compiler_package import load_compiler_module
from test_properties import change, host

PROPERTIES = load_compiler_module("properties")
CONTRACT = load_compiler_module("context_contract")


def request():
    return [{"capability": "proposal.begin", "slots": {"result_kind": "property_changes"}}, change()]


class CompactFixtureTests(unittest.TestCase):
    def test_wire_contains_only_grants_and_does_not_mutate_fixture(self):
        fixture = host()
        fixture["capabilities"]["components"]["Input"]["properties"]["placeholder"].update(
            handlerId="scalar.test-only", valueSchema={"type": "string", "maxLength": 20}, default="测试")
        before = deepcopy(fixture)
        with compact_fixture_context(fixture, PROPERTIES.__package__) as wire:
            caps = wire["capabilities"]
            self.assertIsInstance(caps, load_compiler_module("capability_profile").ResolvedCapabilities)
            self.assertEqual(caps["components"]["Input"]["properties"]["placeholder"],
                             {"operations": before["capabilities"]["components"]["Input"]["properties"]["placeholder"]["operations"]})
            definition = CONTRACT.execution_definition("Input", "placeholder",
                caps["components"]["Input"]["properties"]["placeholder"], caps["propertyRules"])
            self.assertEqual(definition["default"], "测试")
            self.assertEqual(definition["valueSchema"], {"type": "string", "maxLength": 20})
            self.assertEqual(PROPERTIES.compile_property_request(request(), wire, {})["status"], "ready")
        self.assertEqual(fixture, before)

    def test_fixture_rules_are_component_bound_and_narrow_operations(self):
        fixture = host()
        fixture["capabilities"]["components"]["Input"]["properties"]["placeholder"]["operations"] = ["query"]
        with compact_fixture_context(fixture, PROPERTIES.__package__) as wire:
            caps = wire["capabilities"]
            with self.assertRaises(CONTRACT.CapabilityUnavailable):
                CONTRACT.execution_definition("NumberPicker", "placeholder", {"operations": ["query"]}, caps["propertyRules"])
            result = PROPERTIES.compile_property_request(request(), wire, {})
            self.assertEqual(result["diagnostics"][0]["code"], "OPERATION_UNSUPPORTED")

    def test_explicit_malformed_wire_is_not_resigned(self):
        fixture = host()
        fixture["capabilities"]["contextVersion"] = "form_context.v1"
        fixture["capabilities"]["propertyRules"] = {"definitionRef": "sha256:unknown"}
        with compact_fixture_context(fixture, PROPERTIES.__package__) as wire:
            self.assertIs(wire, fixture)
            result = PROPERTIES.compile_property_request(request(), wire, {})
        self.assertEqual(result["diagnostics"][0]["code"], "CONTEXT_CONTRACT_UNSUPPORTED")

    def test_raw_compiler_rejects_handwritten_definitions_and_expired_fixture(self):
        fixture = host()
        self.assertEqual(PROPERTIES.compile_property_request(request(), fixture, {})["diagnostics"][0]["code"],
                         "CONTEXT_CONTRACT_UNSUPPORTED")
        with compact_fixture_context(fixture, PROPERTIES.__package__) as wire:
            self.assertEqual(PROPERTIES.compile_property_request(request(), wire, {})["status"], "ready")
        self.assertEqual(PROPERTIES.compile_property_request(request(), wire, {})["diagnostics"][0]["code"],
                         "PROPERTY_DEFINITION_MISMATCH")


class ConcurrentCompactFixtureTests(unittest.IsolatedAsyncioTestCase):
    async def test_parallel_compilers_keep_independent_local_contracts(self):
        barrier = asyncio.Event()
        started = 0

        async def compile_fixture(allowed):
            nonlocal started
            fixture = host()
            definition = fixture["capabilities"]["components"]["Input"]["properties"]["placeholder"]
            definition.update(handlerId="scalar.test-only", valueSchema={"enum": [allowed]})
            with compact_fixture_context(fixture, PROPERTIES.__package__) as wire:
                started += 1
                if started == 2:
                    barrier.set()
                await barrier.wait()
                result = PROPERTIES.compile_property_request(request(), wire, {})
            return result["status"]

        self.assertEqual(await asyncio.gather(compile_fixture("新"), compile_fixture("其他")),
                         ["ready", "unsupported"])
