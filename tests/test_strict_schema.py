from medscribe.pipeline.strict_schema import make_strict
from medscribe.schemas.prescription import Prescription


def _check_nested_objects(node):
    if isinstance(node, dict):
        assert "default" not in node
        if node.get("type") == "object":
            properties = node.get("properties", {})
            assert node.get("additionalProperties") is False
            assert set(node.get("required", [])) == set(properties)

        for value in node.values():
            _check_nested_objects(value)
    elif isinstance(node, list):
        for item in node:
            _check_nested_objects(item)


def _find_property(node, name):
    if isinstance(node, dict):
        properties = node.get("properties", {})
        if name in properties:
            return properties[name]
        for value in node.values():
            result = _find_property(value, name)
            if result is not None:
                return result
    elif isinstance(node, list):
        for item in node:
            result = _find_property(item, name)
            if result is not None:
                return result
    return None


def test_prescription_schema_is_strict():
    schema = make_strict(Prescription)

    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])


def test_all_nested_schemas_are_strict():
    schema = make_strict(Prescription)
    _check_nested_objects(schema)
    quote_schema = _find_property(schema, "quote")
    assert quote_schema is not None
    assert {"type": "null"} in quote_schema["anyOf"]
