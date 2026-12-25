"""Compile hand-written intrinsic-test contracts into compact host grants.

Only opt-in fixture entry points use this adapter. Production contract tests must
use ``load_compiler_module`` directly, so malformed network input is never signed
or repaired. Validators and execution-definition resolution remain production code.
Fixture defaults add explicit creation grants and intrinsic scalar schemas; missing
compound handlers/schemas remain missing. ContextVar registries keep concurrent runs
isolated and restore packaged contracts outside each call.
"""
from collections.abc import Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from copy import copy, deepcopy
from functools import wraps
from hashlib import sha256
from inspect import iscoroutinefunction
import importlib
import json


_DYNAMIC = frozenset({"operations", "supported", "writable", "readable", "devices", "layouts"})
_PUBLIC_ENTRIES = {
    "proposal": {"compile_form_proposal": 1, "normalize_host_context": 0, "proposal_capabilities": 0},
    "properties": {"compile_property_request": 1},
    "model_context": {"model_host_context": 0},
    "guidance": {"form_creation_fingerprint": 0},
    "field_clarification": {"available_components": 0},
    "completion": {"collect_completion": 0},
    "conversion_guidance": {"collect_conversion_guidance": 0},
}
_REGISTRIES = {}


class _RegistryMap(dict):
    def __init__(self, original, active, key):
        super().__init__(original)
        self.original, self.active, self.key = original, active, key

    def _current(self):
        state = self.active.get()
        return self.original if state is None else state[self.key]

    def __getitem__(self, key):
        return self._current()[key]

    def __iter__(self):
        return iter(self._current())

    def __len__(self):
        return len(self._current())

    def get(self, key, default=None):
        return self._current().get(key, default)

    def items(self):
        return self._current().items()

    def values(self):
        return self._current().values()

    def __contains__(self, key):
        return key in self._current()


class _RulesetRef(str):
    def __new__(cls, original, active):
        result = super().__new__(cls, original)
        result.active = active
        return result

    def __eq__(self, other):
        state = self.active.get()
        return str.__eq__(self, other) if state is None else other == state["ref"]

    def __ne__(self, other):
        return not self == other

    __hash__ = str.__hash__

    def __deepcopy__(self, memo):
        return str(self)


def _registry_scope(package):
    contract = importlib.import_module(f"{package}.context_contract")
    if contract not in _REGISTRIES:
        active = ContextVar(f"{package}.fixture_registry", default=None)
        for key in ("DEFINITIONS", "COMPONENT_DEFINITIONS"):
            setattr(contract, key, _RegistryMap(getattr(contract, key), active, key))
        contract.RULESET_REF = _RulesetRef(contract.RULESET_REF, active)
        _REGISTRIES[contract] = active
    return _REGISTRIES[contract]


def _digest(value):
    return "sha256:" + sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                        separators=(",", ":")).encode("utf-8")).hexdigest()


def _host(value):
    if isinstance(value, Mapping):
        if "capabilities" in value:
            return value
        nested = value.get("context")
    else:
        nested = getattr(value, "context", None)
    return nested if isinstance(nested, Mapping) else None


def _replace_host(value, host):
    if isinstance(value, Mapping):
        if "capabilities" in value:
            return host
        result = dict(value)
        result["context"] = host
        return result
    result = copy(value)
    result.context = host
    return result


@contextmanager
def compact_fixture_context(value, package):
    """Sign a task-local fixture registry for one compiler call or async pipeline."""
    source = _host(value)
    if source is None or not isinstance(source.get("capabilities"), Mapping):
        yield value
        return
    caps = source["capabilities"]
    profile = importlib.import_module(f"{package}.capability_profile")
    if isinstance(caps, profile.ResolvedCapabilities):
        yield value
        return
    # Explicit compact/malformed wire belongs to the real resolver, not this adapter.
    if "propertyRules" in caps or caps.get("contextVersion", "form_context.v1") != "form_context.v1":
        yield value
        return
    # Invalid fixture JSON must reach the real diagnostic validator unchanged.
    validator = importlib.import_module(f"{package}.properties")
    if validator._input_json_diagnostic([], source) is not None:
        yield value
        return
    host = dict(source)
    host["capabilities"] = deepcopy(source["capabilities"])
    caps = host["capabilities"]
    contract = importlib.import_module(f"{package}.capability_profile")
    host["capabilities"] = contract.ResolvedCapabilities(caps)
    caps = host["capabilities"]
    declared_actions = caps.get("actions")
    global_versions = caps.get("supportedActionVersions", [])
    declared_versions = host.get("supportedActionVersions", [])

    def protocol_versions(declaration):
        if isinstance(declaration, str):
            return [declaration]
        if isinstance(declaration, list):
            return deepcopy(declaration)
        if isinstance(declaration, Mapping):
            return [name for name, enabled in declaration.items() if enabled is True]
        return []

    defaults = list(dict.fromkeys([*protocol_versions(global_versions), *protocol_versions(declared_versions)]))
    if declared_actions is None:
        declared_actions = ([name for name in declared_versions if name.startswith("form.")]
                            if isinstance(declared_versions, Mapping) else [])
        if "form_change_actions.v1" in defaults and "form.apply_property_change" not in declared_actions:
            declared_actions.append("form.apply_property_change")
    if isinstance(declared_actions, Mapping):
        caps["actions"] = [name for name, metadata in declared_actions.items()
                           if metadata is not False and not (isinstance(metadata, Mapping) and metadata.get("supported") is False)]
    elif isinstance(declared_actions, list):
        caps["actions"] = deepcopy(declared_actions)
    else:
        caps["actions"] = []
    per_action = {name: deepcopy(defaults) for name in caps["actions"]}
    for declaration in (declared_versions, global_versions):
        if isinstance(declaration, Mapping):
            for name, versions_for_action in declaration.items():
                if name in caps["actions"]:
                    per_action[name] = ([versions_for_action] if isinstance(versions_for_action, str)
                                        else deepcopy(versions_for_action))
    if isinstance(declared_actions, Mapping):
        for name, metadata in declared_actions.items():
            if isinstance(metadata, Mapping):
                versions_for_action = metadata.get("versions", metadata.get("schemaVersions"))
                if versions_for_action is not None:
                    per_action[name] = ([versions_for_action] if isinstance(versions_for_action, str)
                                        else deepcopy(versions_for_action))
    if per_action.get("form.apply_property_change") == ["form_property_actions.v1"]:
        per_action["form.apply_property_change"] = ["form_change_actions.v1"]
    host["supportedActionVersions"] = per_action
    caps["supportedActionVersions"] = sorted({version for versions in per_action.values()
        if isinstance(versions, list) for version in versions if isinstance(version, str)})
    definitions, components, handlers = {}, {}, set()
    catalog = caps.get("components", {})
    if isinstance(catalog, Mapping):
        for component, metadata in catalog.items():
            if not isinstance(metadata, Mapping):
                continue
            if "create" not in metadata and isinstance(metadata.get("writableProps"), list):
                metadata["create"] = {"writableProps": deepcopy(metadata["writableProps"]),
                                      **{key: deepcopy(metadata[key]) for key in ("properties", "devices", "layouts") if key in metadata}}
            if not isinstance(metadata.get("properties"), Mapping):
                continue
            properties = metadata["properties"]
            components[component] = {}
            for prop, definition in properties.items():
                if not isinstance(definition, Mapping):
                    continue
                static = deepcopy(dict(definition))
                for key in (_DYNAMIC - {"operations"}) | {"label", "description", "aliases", "conditions"}:
                    static.pop(key, None)
                # Empty handler/schema preserve intrinsic rejection tests rather
                # than borrowing the production component's stronger contract.
                static.setdefault("handlerId", "")
                rules_module = importlib.import_module(f"{package}.components")
                if component in rules_module.PROPERTY_COMPONENTS:
                    rules = rules_module.get_component_rules(component)
                    rule = rules.properties.get(prop)
                    if rule and not rule.handler_required and "handlerId" not in definition:
                        static["handlerId"] = "scalar.v1"
                        if "valueSchema" not in static and "schema" not in static:
                            static["valueSchema"] = rules.intrinsic_schema(prop) or {}
                if "schema" not in static:
                    static.setdefault("valueSchema", {})
                static.setdefault("operations", [])
                if "savedLock" in static:
                    static["lockAfterSave"] = static["savedLock"]
                ref = _digest(static)
                definitions[ref] = static
                components[component][prop] = ref
                if isinstance(static["handlerId"], str) and static["handlerId"]:
                    handlers.add(static["handlerId"])
                properties[prop] = {key: deepcopy(item) for key, item in definition.items() if key in _DYNAMIC}
    ref = _digest(components)
    if components:
        caps["propertyRules"] = {"definitionRef": ref, "handlers": sorted(handlers),
                                 "devices": ["pc"], "layouts": ["flow"]}
    active = _registry_scope(package)
    token = active.set({"DEFINITIONS": definitions, "COMPONENT_DEFINITIONS": components, "ref": ref})
    try:
        yield _replace_host(value, host)
    finally:
        active.reset(token)


class FixtureCompilerModule:
    """Opt-in facade; patch.object still targets the actual imported module."""
    def __init__(self, module):
        object.__setattr__(self, "_module", module)

    def __getattr__(self, name):
        module = self._module
        function = getattr(module, name)
        index = _PUBLIC_ENTRIES.get(module.__name__.rsplit(".", 1)[-1], {}).get(name)
        if index is None:
            return function

        if iscoroutinefunction(function):
            @wraps(function)
            async def invoke_async(*args, **kwargs):
                with compact_fixture_context(args[index], module.__package__) as context:
                    arguments = list(args)
                    arguments[index] = context
                    return await function(*arguments, **kwargs)
            return invoke_async

        @wraps(function)
        def invoke(*args, **kwargs):
            if len(args) <= index:
                return function(*args, **kwargs)
            with compact_fixture_context(args[index], module.__package__) as context:
                arguments = list(args)
                arguments[index] = context
                if name == "model_host_context" and len(args) == 1 and "scope" not in kwargs:
                    kwargs["scope"] = explicit_fixture_scope(context)
                return function(*arguments, **kwargs)
        return invoke

    def __setattr__(self, name, value):
        setattr(self._module, name, value)


def fixture_compiler_module(module):
    return FixtureCompilerModule(module) if module.__name__.rsplit(".", 1)[-1] in _PUBLIC_ENTRIES else module


def explicit_fixture_scope(host):
    """Isolate final-IR tests from the independently tested analysis model call."""
    components = host.get("capabilities", {}).get("components", {})
    properties = [{"component_name": component, "property": prop}
                  for component, metadata in components.items() if isinstance(metadata, Mapping)
                  for prop in metadata.get("properties", {})]
    nodes = []

    def visit(value):
        if isinstance(value, Mapping):
            if isinstance(value.get("id"), str) and value["id"] and "componentName" in value:
                nodes.append(value["id"])
            for key in ("fields", "children"):
                visit(value.get(key))
        elif isinstance(value, list):
            for child in value:
                visit(child)
    visit(host.get("currentSchema", {}))
    return {"components": list(components), "properties": properties, "node_ids": nodes}


def fixture_agent_entry(function, package=None):
    package = package or function.__module__.rsplit(".", 1)[0] + ".form_generation"

    @wraps(function)
    async def invoke(step, *args, **kwargs):
        with compact_fixture_context(step, package) as context:
            return await function(context, *args, **kwargs)
    return invoke
