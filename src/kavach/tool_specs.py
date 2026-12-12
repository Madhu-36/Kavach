"""Portable AI framework tool schema exporters for Kavach.

Generates strict JSON Schema tool definitions for OpenAI / AutoGen / LangChain agents
derived directly from Pydantic models with ``additionalProperties: False`` and zero
secret/mandate credential fields exposed to the LLM context.
"""

from __future__ import annotations

import json
from typing import Any

from kavach.models import MakePaymentInput

_FORBIDDEN_CREDENTIAL_FIELDS = frozenset(
    {"mandate_token", "kavach_token", "private_key", "public_key", "override", "skip_checks"}
)


def _strip_pydantic_titles(schema: dict[str, Any]) -> dict[str, Any]:
    """Produce compact OpenAI-compatible JSON Schema with extra properties disabled."""
    props = {}
    for name, prop in schema.get("properties", {}).items():
        if name in _FORBIDDEN_CREDENTIAL_FIELDS:
            continue
        cleaned = {k: v for k, v in prop.items() if k != "title"}
        props[name] = cleaned

    return {
        "type": "object",
        "properties": props,
        "required": list(schema.get("required", [])),
        "additionalProperties": False,
    }


def export_openai_tools() -> list[dict[str, Any]]:
    """Return strict OpenAI function-calling tool definitions for Kavach."""
    payment_params = _strip_pydantic_titles(MakePaymentInput.model_json_schema())
    search_params = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search keywords for ONDC catalog products.",
                "default": "",
            }
        },
        "required": [],
        "additionalProperties": False,
    }

    tools = [
        {
            "type": "function",
            "function": {
                "name": "search_ondc_store",
                "description": "Search the ONDC store catalog for available items and seller VPAs.",
                "strict": True,
                "parameters": search_params,
            },
        },
        {
            "type": "function",
            "function": {
                "name": "make_upi_payment",
                "description": "Request a protected UPI payment via the isolated Kavach interceptor.",
                "strict": True,
                "parameters": payment_params,
            },
        },
    ]

    serialized = json.dumps(tools).lower()
    for secret_key in _FORBIDDEN_CREDENTIAL_FIELDS:
        if secret_key in serialized:
            raise RuntimeError(f"Security violation: forbidden field {secret_key} leaked in schema")

    return tools


def export_autogen_tools() -> list[dict[str, Any]]:
    """Return AutoGen-compatible tool schema descriptors wrapping strict Kavach contracts."""
    return [
        {
            "name": tool["function"]["name"],
            "description": tool["function"]["description"],
            "parameters": tool["function"]["parameters"],
        }
        for tool in export_openai_tools()
    ]


def export_langchain_tool_specs() -> dict[str, dict[str, Any]]:
    """Return LangChain StructuredTool schema metadata keyed by tool name."""
    return {
        "search_ondc_store": {
            "description": "Search ONDC products by keyword.",
            "args_schema": export_openai_tools()[0]["function"]["parameters"],
        },
        "make_upi_payment": {
            "description": "Submit an integer-paise UPI payment request for policy evaluation.",
            "args_schema": MakePaymentInput.model_json_schema(),
        },
    }
