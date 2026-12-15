"""Reproduce static profiles and reject drifting designer exports at build time."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest

from compiler_package import load_compiler_module

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("form_agent_profile_sync_tests", ROOT / "sync_component_contracts.py")
SYNC = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SYNC)
BASELINE = load_compiler_module("components.definitions._shared.capability_profiles")
CONTRACTS = load_compiler_module("components.definitions._shared.execution_contracts")


def export():
    return {"format": SYNC.PROFILE_FORMAT, "profileVersion": "designer-capabilities.v1",
            "propertyRulesRef": BASELINE.PROPERTY_RULES_REF, "profileRef": BASELINE.PROFILE_REF,
            "modes": deepcopy(BASELINE.CAPABILITY_PROFILES)}


def resign(source):
    source["profileRef"] = SYNC.fingerprint({key: source[key] for key in ("profileVersion", "propertyRulesRef", "modes")})
    return source


class ProfileSyncTests(unittest.TestCase):
    def test_real_profile_reproduces_packaged_source(self):
        source = export()
        before = deepcopy(source)
        self.assertEqual(SYNC.render_profiles(source), SYNC.PROFILE_OUTPUT.read_text(encoding="utf-8"))
        self.assertEqual(source, before)

    def test_generated_profile_restores_exact_verified_data_and_references(self):
        source = export()
        restored = {}
        exec(compile(SYNC.render_profiles(source), str(SYNC.PROFILE_OUTPUT), "exec"), restored)
        self.assertEqual(restored["CAPABILITY_PROFILES"], source["modes"])
        self.assertEqual(restored["PROFILE_REF"], source["profileRef"])
        self.assertEqual(restored["PROPERTY_RULES_REF"], source["propertyRulesRef"])
        self.assertEqual(SYNC.fingerprint({"profileVersion": source["profileVersion"],
            "propertyRulesRef": restored["PROPERTY_RULES_REF"], "modes": restored["CAPABILITY_PROFILES"]}),
            source["profileRef"])

    def test_object_order_does_not_change_output_or_digest(self):
        def reverse(value):
            if isinstance(value, dict):
                return {key: reverse(value[key]) for key in reversed(value)}
            if isinstance(value, list):
                return [reverse(item) for item in value]
            return value
        self.assertEqual(SYNC.render_profiles(reverse(export())), SYNC.render_profiles(export()))

    def test_unbound_static_change_and_wrong_rule_reference_are_rejected(self):
        source = export()
        source["modes"]["mobile/grid"]["capabilities"]["propertyEditing"]["enabled"] = True
        with self.assertRaisesRegex(ValueError, "full baseline"):
            SYNC.render_profiles(source)
        source = export()
        source["propertyRulesRef"] = "sha256:unknown"
        with self.assertRaisesRegex(ValueError, "disagree"):
            SYNC.render_profiles(resign(source))

    def test_unknown_structure_or_dynamic_profile_data_is_rejected_even_when_resigned(self):
        sources = []
        source = export()
        source["unexpected"] = True
        sources.append(source)
        source = export()
        source["profileVersion"] = "unknown.v1"
        sources.append(source)
        source = export()
        del source["modes"]["pc/grid"]
        sources.append(source)
        source = export()
        del source["modes"]["pc/flow"]["supportedActionVersions"]
        sources.append(source)
        for key, value in (("contextVersion", "form_context.v2"), ("nodePolicies", {}), ("propertyCatalog", {})):
            source = export()
            source["modes"]["pc/flow"]["capabilities"][key] = value
            sources.append(source)
        for source in sources:
            with self.subTest(source_keys=list(source)), self.assertRaises(ValueError):
                SYNC.render_profiles(resign(source))

    def test_grants_cannot_exceed_verified_property_definitions_even_when_resigned(self):
        for mutation in ("component", "property", "operation", "empty", "handler", "definitionRef", "schema"):
            with self.subTest(mutation=mutation):
                source = export()
                caps = source["modes"]["pc/flow"]["capabilities"]
                properties = caps["components"]["Input"]["properties"]
                if mutation == "component":
                    caps["components"]["UnknownComponent"] = {}
                elif mutation == "property":
                    properties["unknownProperty"] = {"operations": ["set"]}
                elif mutation == "operation":
                    properties["label"]["operations"].append("unknown")
                elif mutation == "empty":
                    properties["label"]["operations"] = []
                elif mutation == "handler":
                    reference = CONTRACTS.COMPONENT_DEFINITIONS["Input"]["label"]
                    caps["propertyRules"]["handlers"].remove(CONTRACTS.DEFINITIONS[reference]["handlerId"])
                elif mutation == "definitionRef":
                    caps["propertyRules"]["definitionRef"] = "sha256:unknown"
                else:
                    properties["label"]["valueSchema"] = {"type": "string"}
                with self.assertRaises(ValueError):
                    SYNC.render_profiles(resign(source))


if __name__ == "__main__":
    unittest.main()
