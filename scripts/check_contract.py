"""Check the complete health types file against FastAPI OpenAPI."""

import json
import sys
from pathlib import Path


def generate(schema: dict) -> str:
    responses = schema["paths"]["/health"]["get"]["responses"]
    lines = []
    for code, name, status in (
        ("200", "HealthOk", "ok"),
        ("503", "HealthUnavailable", "unavailable"),
    ):
        model = responses[code]["content"]["application/json"]["schema"]
        if model.get("$ref") != f"#/components/schemas/{name}":
            raise ValueError(f"{code}: expected {name}")
        component = schema["components"]["schemas"][name]
        properties = component["properties"]
        if (
            component.get("required") != ["status"]
            or set(properties) != {"status"}
            or properties["status"].get("type") != "string"
            or properties["status"].get("const") != status
        ):
            raise ValueError(f"{name}: OpenAPI status mismatch")
        literal = properties["status"]["const"]
        lines.append(f"export type {name} = {{ status: '{literal}' }}\n")
    return "".join(lines)


if __name__ == "__main__":
    generated = generate(json.load(sys.stdin))
    path = Path("apps/web/src/health-types.ts")
    if "--write" in sys.argv:
        path.write_text(generated)
    elif generated != path.read_text():
        raise SystemExit(f"{path} differs from OpenAPI. Run make types and review changes.")
    print("Health response types match OpenAPI")
