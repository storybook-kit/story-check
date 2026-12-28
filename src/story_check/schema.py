"""The small pieces of JSON schema that the checkers build their answers from."""
from __future__ import annotations

TEXT, FLAG, NUMBER = {"type": "string"}, {"type": "boolean"}, {"type": "integer"}
BOX = {"type": "array", "items": NUMBER, "minItems": 4, "maxItems": 4}


def obj(**properties):
    """An object that has all of these properties and no others."""
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def array(item):
    return {"type": "array", "items": item}


def choice(options):
    return {"type": "string", "enum": list(options)}
