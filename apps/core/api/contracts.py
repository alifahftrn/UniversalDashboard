import json
from pathlib import Path

import yaml

from django.conf import settings
from jsonschema import Draft202012Validator
from openapi_spec_validator import validate


CONTRACT_DIRECTORY = (
    Path(settings.BASE_DIR)
    / "docs"
    / "contracts"
)

OPENAPI_FILE = CONTRACT_DIRECTORY / "openapi-v1.yaml"


def load_openapi():
    with OPENAPI_FILE.open(
        "r",
        encoding="utf-8",
    ) as file:
        return yaml.safe_load(file)


def load_contract_fixture(filename):
    file_path = CONTRACT_DIRECTORY / filename

    with file_path.open(
        "r",
        encoding="utf-8",
    ) as file:
        return json.load(file)


def validate_openapi_document(document):
    validate(document)


def resolve_reference(document, reference):
    if not reference.startswith("#/"):
        raise ValueError(
            "Only local OpenAPI references are supported."
        )

    result = document

    for part in reference[2:].split("/"):
        key = part.replace(
            "~1",
            "/",
        ).replace(
            "~0",
            "~",
        )

        result = result[key]

    return result


def resolve_node(document, node):
    visited = set()

    while "$ref" in node:
        reference = node["$ref"]

        if reference in visited:
            raise ValueError(
                "Circular OpenAPI reference."
            )

        visited.add(reference)

        node = resolve_reference(
            document,
            reference,
        )

    return node


def get_operation(document, path, method):
    return document["paths"][path][method.lower()]


def get_request_media(document, path, method):
    operation = get_operation(
        document,
        path,
        method,
    )

    request_body = resolve_node(
        document,
        operation["requestBody"],
    )

    return request_body["content"]["application/json"]


def get_response_media(
    document,
    path,
    method,
    status,
):
    operation = get_operation(
        document,
        path,
        method,
    )

    response = resolve_node(
        document,
        operation["responses"][str(status)],
    )

    return response["content"]["application/json"]


def validate_payload(document, schema, payload):
    root_schema = {
        "$schema": (
            "https://json-schema.org/draft/2020-12/schema"
        ),
        "components": document.get(
            "components",
            {},
        ),
        "allOf": [schema],
    }

    validator = Draft202012Validator(
        root_schema,
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )

    validator.validate(payload)


def validate_request_payload(
    document,
    path,
    method,
    payload,
):
    media = get_request_media(
        document,
        path,
        method,
    )

    validate_payload(
        document,
        media["schema"],
        payload,
    )


def validate_response_payload(
    document,
    path,
    method,
    status,
    payload,
):
    media = get_response_media(
        document,
        path,
        method,
        status,
    )

    validate_payload(
        document,
        media["schema"],
        payload,
    )