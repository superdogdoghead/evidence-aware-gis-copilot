"""Reviewed DeepSeek transport and decoder from V1.0.0 commit 5b1c42e.

Extracted from mapping_provider.py and ingest.py under the release MIT license.
The experiment owns its own request and approval contract.
"""

from contextlib import closing
from contextvars import ContextVar
import http.client
import json
import math
import os
import re
import ssl


def decode(raw):
    def pairs(items):
        if len(dict(items)) != len(items):
            raise ValueError("Duplicate JSON member")
        return dict(items)

    def invalid(_):
        raise ValueError("Non-finite JSON number")

    def finite(value):
        parsed = float(value)
        if not math.isfinite(parsed):
            return invalid(value)
        return parsed

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid, parse_float=finite)

DEEPSEEK_HOST = "api.deepseek.com"

DEEPSEEK_PATH = "/responses"

DEEPSEEK_HEADERS = {"Content-Type": "application/json"}

DEEPSEEK_MODEL = "deepseek-flash"

DEEPSEEK_MODEL_VERSION = "DeepSeek-V4.1-Flash-1017"

DEEPSEEK_KEY = "DEEPSEEK_API_KEY"

DEEPSEEK_STAGE_OBSERVER = ContextVar("deepseek_stage_observer", default=None)

MAX_BODY = 64 * 1024

MAX_REPLY = 8192

class MappingError(ValueError):
    """Fixed messages for the browser. Provider payloads are never logged."""

def deepseek_stage(stage, **details):
    observer = DEEPSEEK_STAGE_OBSERVER.get()
    if observer is not None:
        observer(stage, details)

def deepseek_transport(body):
    key = os.environ.get(DEEPSEEK_KEY, "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,512}", key):
        raise MappingError("DeepSeek is not configured. Set a valid DEEPSEEK_API_KEY in the server environment.")
    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_default_certs()
        connection = http.client.HTTPSConnection(DEEPSEEK_HOST, timeout=5, context=context)
    except (OSError, ValueError, TypeError):
        raise MappingError("DeepSeek HTTPS setup failed on this computer.") from None
    try:
        # Some Windows Python builds expose close() without the context manager protocol.
        with closing(connection):
            deepseek_stage("connection_object_created")
            deepseek_stage("connection_started")
            connection.connect()
            connection.sock.settimeout(20)
            deepseek_stage("request_transmission_started")
            connection.request("POST", DEEPSEEK_PATH, body=body,
                               headers=DEEPSEEK_HEADERS | {"Authorization": f"Bearer {key}"})
            deepseek_stage("request_write_completed")
            with closing(connection.getresponse()) as response:
                deepseek_stage("http_response_received", http_status=response.status)
                return response.status, response.read(MAX_BODY + 1) if response.status == 200 else b""
    except TimeoutError:
        raise MappingError("The DeepSeek request timed out.") from None
    except (OSError, http.client.HTTPException):
        raise MappingError("The DeepSeek connection could not be completed.") from None

def deepseek_usage(value):
    if type(value) is not dict:
        return {}
    usage = {key: value[key] for key in ("input_tokens", "output_tokens", "total_tokens")
             if type(value.get(key)) is int and value[key] >= 0}
    details = value.get("output_tokens_details")
    if type(details) is dict and type(details.get("reasoning_tokens")) is int and details["reasoning_tokens"] >= 0:
        usage["output_tokens_details"] = {"reasoning_tokens": details["reasoning_tokens"]}
    return usage

def read_deepseek_output(http_status, body):
    if http_status != 200:
        raise MappingError({
            401: "DeepSeek rejected the credential.", 403: "DeepSeek refused access.",
            429: "DeepSeek rate limit or quota reached.", 503: "DeepSeek is unavailable.",
        }.get(http_status, f"DeepSeek returned HTTP {http_status}."))
    if not 0 < len(body) <= MAX_BODY:
        raise MappingError("The DeepSeek response exceeded its allowed size or was empty.")
    try:
        reply = decode(body)
        if type(reply) is not dict:
            raise MappingError("Invalid DeepSeek Responses envelope.")
        incomplete = reply.get("incomplete_details")
        if type(incomplete) is dict and incomplete.get("reason") == "max_output_tokens":
            raise MappingError("DeepSeek reached the output token limit before completing the response.")
        if reply.get("status") != "completed" or reply.get("error") or incomplete:
            raise MappingError("DeepSeek did not return a completed response.")
        if reply.get("model") not in (DEEPSEEK_MODEL, DEEPSEEK_MODEL_VERSION):
            raise MappingError("The DeepSeek response model differs from the approved model.")
        output = reply.get("output")
        if type(output) is not list or any(type(item) is not dict or item.get("type") not in
                                           ("reasoning", "message") for item in output):
            raise MappingError("The DeepSeek response contained an unsupported output item.")
        messages = [item for item in output if item["type"] == "message"]
        if len(messages) != 1 or messages[0].get("role") != "assistant" or messages[0].get("status") != "completed":
            raise MappingError("DeepSeek did not return one completed assistant message.")
        parts = messages[0].get("content")
        if type(parts) is not list or not parts or any(type(part) is not dict or part.get("type") != "output_text"
                                                        or type(part.get("text")) is not str for part in parts):
            raise MappingError("The DeepSeek assistant message did not contain structured output text.")
        answer = "".join(part["text"] for part in parts)
        if not answer.strip() or len(answer.encode("utf-8")) > MAX_REPLY:
            raise MappingError("The DeepSeek output text exceeded its allowed size or was blank.")
        proposal = decode(answer)
        deepseek_stage("response_parsed")
        return proposal, deepseek_usage(reply.get("usage"))
    except MappingError:
        raise
    except (ValueError, KeyError, TypeError, RecursionError):
        raise MappingError("Invalid DeepSeek structured response.") from None
