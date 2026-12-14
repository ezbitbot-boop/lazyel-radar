"""작은 JSON Schema 검사기.

공식 plugin.json 스키마와 Lazyel 계약 스키마(contract/)가 쓰는 부분만 안다.
코어의 lib/schema.mjs와 같은 범위이고, 의존 패키지 없이 오프라인으로 돈다.
"""

import re


def _type_of(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "integer" if value.is_integer() else "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _is_type(wanted: str, value) -> bool:
    actual = _type_of(value)
    return wanted == actual or (wanted == "number" and actual == "integer")


def _resolve(root: dict, ref: str):
    if not ref.startswith("#/"):
        raise ValueError(f"unsupported $ref: {ref}")
    node = root
    for key in ref[2:].split("/"):
        node = node.get(key) if isinstance(node, dict) else None
    return node


def _walk(root, schema, value, path, out):
    if "$ref" in schema:
        target = _resolve(root, schema["$ref"])
        if target is None:
            out.append(f"{path}: unresolved $ref {schema['$ref']}")
        else:
            _walk(root, target, value, path, out)
        return
    if "const" in schema and (value != schema["const"] or _type_of(value) != _type_of(schema["const"])):
        out.append(f"{path}: must equal {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        out.append(f"{path}: must be one of {', '.join(map(str, schema['enum']))}")
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is_type(t, value) for t in types):
            out.append(f"{path}: expected {'|'.join(types)}, got {_type_of(value)}")
            return
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{path}: does not match {schema['pattern']}")
        if "minLength" in schema and len(value) < schema["minLength"]:
            out.append(f"{path}: shorter than {schema['minLength']}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            out.append(f"{path}: longer than {schema['maxLength']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            out.append(f"{path}: below {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            out.append(f"{path}: above {schema['maximum']}")
    if isinstance(value, list):
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            out.append(f"{path}: more than {schema['maxItems']} items")
        if "minItems" in schema and len(value) < schema["minItems"]:
            out.append(f"{path}: fewer than {schema['minItems']} items")
        if "items" in schema:
            for i, item in enumerate(value):
                _walk(root, schema["items"], item, f"{path}[{i}]", out)
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                out.append(f'{path}: missing "{key}"')
        props = schema.get("properties", {})
        extra = schema.get("additionalProperties")
        for key, item in value.items():
            if key in props:
                _walk(root, props[key], item, f"{path}.{key}", out)
            elif extra is False:
                out.append(f'{path}: unknown key "{key}"')
            elif isinstance(extra, dict):
                _walk(root, extra, item, f"{path}.{key}", out)
    for word, wanted in (("oneOf", lambda n: n == 1), ("anyOf", lambda n: n >= 1)):
        if word not in schema:
            continue
        hits = 0
        for option in schema[word]:
            errors = []
            _walk(root, option, value, path, errors)
            hits += not errors
        if not wanted(hits):
            out.append(f"{path}: matches {hits} of {word} options")


def validate(schema: dict, value) -> list:
    """위반을 "경로: 내용" 문자열 목록으로 돌려준다. 비어 있으면 통과다."""
    out = []
    _walk(schema, schema, value, "$", out)
    return out
