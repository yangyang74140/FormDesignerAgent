"""Expose mode-compatible candidates without changing compiler authorization."""

from copy import deepcopy
from typing import Any, Mapping

from .components import PROPERTY_COMPONENTS, get_component_rules
from .components.validation import Rejected, validate_schema
from .host import component_catalog
from .modes import CapabilityUnavailable, canonical_canvas, require_flow, validate_scope


def model_host_context(context: Mapping[str, Any]) -> dict[str, Any]:
    result = deepcopy(dict(context))
    result["canvas"] = canonical_canvas(context.get("canvas"))
    caps = result.get("capabilities")
    if not isinstance(caps, dict):
        return result
    catalog = component_catalog(caps)
    filtered = {}
    for name, metadata in catalog.items():
        try:
            device, _ = require_flow(context)
            validate_scope(metadata, context, name)
            if metadata.get("supported") is False:
                continue
        except CapabilityUnavailable:
            continue
        metadata = deepcopy(metadata)
        sources = [metadata]
        if "create" in metadata:
            create = metadata["create"]
            try:
                if not isinstance(create, Mapping) or create.get("supported") is False:
                    raise CapabilityUnavailable("UNSUPPORTED_COMPONENT", "新增未开放")
                validate_scope(create, context, name)
                sources.append(create)
            except CapabilityUnavailable:
                metadata["create"] = {"supported": False, "writableProps": []}
        for source in sources:
            if name in PROPERTY_COMPONENTS:
                creation = source is not metadata or "create" not in metadata
                if creation:
                    from .creation import creation_schemas
                    local = set(creation_schemas(name))
                else:
                    local = get_component_rules(name).raw_property_names()
                if creation:
                    declared = source.get("writableProps", source.get("editableProps", []))
                    source["creationPropsSchema"] = {"type": "object", "additionalProperties": False,
                        "properties": {key: value for key, value in creation_schemas(name).items() if isinstance(declared, list) and key in declared}}
                if local is not None:
                    for key in ("writableProps", "editableProps"):
                        if isinstance(source.get(key), list):
                            source[key] = [prop for prop in source[key] if prop in local]
            definitions = source.get("properties")
            if not isinstance(definitions, dict):
                continue
            allowed = {}
            unregistered = set()
            for prop, definition in definitions.items():
                try:
                    if not isinstance(definition, Mapping) or definition.get("supported") is False:
                        continue
                    validate_scope(definition, context, f"{name}.{prop}")
                    if name in PROPERTY_COMPONENTS:
                        rules = get_component_rules(name)
                        if source is metadata and rules.canonical_property(prop) not in rules.properties:
                            unregistered.add(prop)
                            continue
                        display = rules.property_metadata(prop)
                        if display:
                            aliases = definition.get("aliases", [])
                            display["aliases"] = list(dict.fromkeys([
                                *display["aliases"],
                                *([alias for alias in aliases if isinstance(alias, str)] if isinstance(aliases, list) else []),
                            ]))
                            schema = definition.get("valueSchema", definition.get("schema"))
                            if schema and "options" in display:
                                options = []
                                for option in display["options"]:
                                    try:
                                        validate_schema(option["value"], schema)
                                        options.append(option)
                                    except Rejected:
                                        continue
                                display["options"] = options
                            definition = {**definition, **display}
                    allowed[prop] = definition
                except CapabilityUnavailable:
                    continue
            source["properties"] = allowed
            for key in ("writableProps", "editableProps"):
                if isinstance(source.get(key), list):
                    source[key] = [p for p in source[key] if p not in definitions or p in allowed or p in unregistered]
        if device != "pc":
            metadata.pop("properties", None)
        filtered[name] = metadata
    for key in ("componentCatalog", "componentCapabilities"):
        caps.pop(key, None)
    caps["components"] = filtered
    return result
