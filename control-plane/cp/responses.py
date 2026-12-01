# SPDX-License-Identifier: Apache-2.0
"""Adattatore OpenAI Responses API (`/v1/responses`) sopra la pipeline di `cp/chat.py`.

Perché un modulo separato che delega a `v1_chat_completions`:
1. Client moderni come `go-bot` (`thirdparty/llm`), OpenAI SDK (`client.responses`)
   e Codex CLI parlano `/v1/responses` invece di `/v1/chat/completions`.
2. Tutta la logica vitale di HyperSpace — routing sulla mesh (OMEN/ASUS/Mac),
   tetto `num_ctx` per VRAM, iniezione skill Forge, tool loop SearXNG/connettori,
   passthrough dei tool del client, review gate LAYA e fallback OmniRoute —
   vive già in `cp/chat.py` ed è coperta da test strutturali sull'AST di
   `v1_chat_completions`.
3. Traducendo il contratto `Responses <-> Chat Completions` ai bordi, `/v1/responses`
   eredita il 100% delle capacità della mesh senza duplicare stato o toccare
   l'AST di `v1_chat_completions`.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Iterable, Iterator

from flask import Blueprint, Response, current_app, jsonify, request, stream_with_context

from cp import chat as cp_chat
from cp.http import _sse_headers
from shared.forge_skills import attach_skills

_bp_responses = Blueprint("responses", __name__)


def monta_responses(app):
    """Registra la rotta `/v1/responses` sull'app Flask del Control Plane."""
    app.register_blueprint(_bp_responses)
    return app


# ── Traduzione Richiesta: OpenAI Responses -> Chat Completions ───────────────


def _extract_responses_text_blocks(blocks: Any, *, sep: str = "") -> str:
    if isinstance(blocks, str):
        return blocks
    if not isinstance(blocks, list):
        return str(blocks) if blocks is not None else ""
    parts: list[str] = []
    for block in blocks:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict):
            btype = str(block.get("type") or "")
            if btype in ("input_text", "output_text", "text", "reasoning_text", "summary_text"):
                parts.append(str(block.get("text") or ""))
            elif btype == "refusal":
                parts.append(str(block.get("refusal") or ""))
            else:
                parts.append(json.dumps(block, ensure_ascii=False))
    return sep.join(parts)


def _convert_responses_message_content(role: str, content: Any) -> str | list[dict[str, Any]]:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return str(content)

    chat_parts: list[dict[str, Any]] = []
    has_non_text = False
    for block in content:
        if isinstance(block, str):
            chat_parts.append({"type": "text", "text": block})
            continue
        if not isinstance(block, dict):
            raise ValueError("content block must be an object or string")
        btype = str(block.get("type") or "text")
        if btype in ("input_text", "output_text", "text", "summary_text"):
            chat_parts.append({"type": "text", "text": str(block.get("text") or "")})
        elif btype == "refusal":
            chat_parts.append({"type": "text", "text": str(block.get("refusal") or "")})
        elif btype in ("input_image", "image_url"):
            if role == "assistant":
                raise ValueError("assistant messages cannot replay input_image blocks")
            raw_img = block.get("image_url")
            detail = str(block.get("detail") or "auto")
            if isinstance(raw_img, dict):
                url = str(raw_img.get("url") or "").strip()
                detail = str(raw_img.get("detail") or detail)
            else:
                url = str(raw_img or block.get("url") or "").strip()
            if not url:
                raise ValueError("input_image requires a non-empty image_url")
            has_non_text = True
            chat_parts.append({
                "type": "image_url",
                "image_url": {"url": url, "detail": detail},
            })
        else:
            raise ValueError(f"unsupported content block type '{btype}'")

    if role == "assistant" or not has_non_text:
        return "".join(p.get("text", "") for p in chat_parts if p.get("type") == "text")
    return chat_parts


def _convert_responses_tools(tools: Any) -> list[dict[str, Any]]:
    if tools is None:
        return []
    if not isinstance(tools, list):
        raise ValueError("field 'tools' must be a list")
    converted: list[dict[str, Any]] = []
    for tool in tools:
        if not isinstance(tool, dict):
            raise ValueError("each tool definition must be an object")
        ttype = str(tool.get("type") or "function")
        if ttype == "function":
            if isinstance(tool.get("function"), dict):
                fn = dict(tool["function"])
            else:
                name = str(tool.get("name") or "").strip()
                if not name:
                    raise ValueError("function tool requires a non-empty 'name'")
                fn = {
                    "name": name,
                    "description": str(tool.get("description") or ""),
                    "parameters": tool.get("parameters") if isinstance(tool.get("parameters"), dict) else {},
                }
                if "strict" in tool and tool["strict"] is not None:
                    fn["strict"] = bool(tool["strict"])
            if not str(fn.get("name") or "").strip():
                raise ValueError("function tool requires a non-empty 'name'")
            converted.append({"type": "function", "function": fn})
        elif ttype in ("web_search", "web_search_preview"):
            # Marker hosted di OpenAI: il CP espone già il proprio web_search nativo.
            continue
        else:
            raise ValueError(f"unsupported tool type '{ttype}'")
    return converted


def _convert_responses_tool_choice(tool_choice: Any) -> Any:
    if tool_choice is None:
        return None
    if isinstance(tool_choice, str):
        return tool_choice
    if isinstance(tool_choice, dict):
        if "function" in tool_choice:
            return tool_choice
        if tool_choice.get("type") == "function" and tool_choice.get("name"):
            return {"type": "function", "function": {"name": str(tool_choice["name"])}}
        if tool_choice.get("type") in ("auto", "none", "required"):
            return str(tool_choice["type"])
    return tool_choice


def _convert_responses_text_format(text_cfg: Any) -> dict[str, Any] | None:
    if not isinstance(text_cfg, dict):
        return None
    fmt = text_cfg.get("format")
    if not isinstance(fmt, dict):
        return None
    ftype = str(fmt.get("type") or "").strip()
    if not ftype or ftype == "text":
        return None
    if ftype == "json_object":
        return {"type": "json_object"}
    if ftype == "json_schema":
        if "json_schema" in fmt and isinstance(fmt["json_schema"], dict):
            return {"type": "json_schema", "json_schema": fmt["json_schema"]}
        js: dict[str, Any] = {
            "name": str(fmt.get("name") or "response"),
            "schema": fmt.get("schema") if isinstance(fmt.get("schema"), dict) else {},
        }
        if "strict" in fmt and fmt["strict"] is not None:
            js["strict"] = bool(fmt["strict"])
        if "description" in fmt and fmt["description"]:
            js["description"] = str(fmt["description"])
        return {"type": "json_schema", "json_schema": js}
    return None


def responses_to_chat_request(payload: Any) -> dict[str, Any]:
    """Converte un body `POST /v1/responses` in un body `/v1/chat/completions`."""
    if not isinstance(payload, dict):
        raise ValueError("request body must be a JSON object")

    if "max_output_tokens" in payload and payload["max_output_tokens"] is not None:
        mot = payload["max_output_tokens"]
        if isinstance(mot, bool) or not isinstance(mot, int) or mot < 1:
            raise ValueError("max_output_tokens must be a positive integer")
    else:
        mot = None

    messages: list[dict[str, Any]] = []
    instructions = payload.get("instructions")
    if instructions is not None:
        if not isinstance(instructions, str):
            raise ValueError("field 'instructions' must be a string")
        if instructions.strip():
            messages.append({"role": "system", "content": instructions})

    if "input" in payload and payload["input"] is not None:
        raw_input = payload["input"]
        if isinstance(raw_input, str):
            messages.append({"role": "user", "content": raw_input})
        elif isinstance(raw_input, list):
            pending_reasoning: list[str] = []
            last_assistant_idx: int | None = None

            def _flush_reasoning() -> None:
                nonlocal last_assistant_idx
                if pending_reasoning:
                    messages.append({
                        "role": "assistant",
                        "content": "",
                        "reasoning_content": "".join(pending_reasoning),
                    })
                    last_assistant_idx = len(messages) - 1
                    pending_reasoning.clear()

            for idx, item in enumerate(raw_input):
                if isinstance(item, str):
                    _flush_reasoning()
                    messages.append({"role": "user", "content": item})
                    last_assistant_idx = None
                    continue
                if not isinstance(item, dict):
                    raise ValueError(f"input[{idx}] must be an object or string")

                itype = str(item.get("type") or ("message" if "role" in item else "")).strip()
                if itype == "message":
                    raw_role = str(item.get("role") or "user").strip().lower()
                    role = "system" if raw_role == "developer" else raw_role
                    if role not in ("system", "user", "assistant", "tool"):
                        raise ValueError(f"unsupported message role '{raw_role}'")
                    if role != "assistant":
                        _flush_reasoning()
                    conv_content = _convert_responses_message_content(role, item.get("content"))
                    msg: dict[str, Any] = {"role": role, "content": conv_content}
                    if role == "assistant" and pending_reasoning:
                        msg["reasoning_content"] = "".join(pending_reasoning)
                        pending_reasoning.clear()
                    messages.append(msg)
                    last_assistant_idx = (len(messages) - 1) if role == "assistant" else None

                elif itype == "reasoning":
                    r_text = _extract_responses_text_blocks(item.get("content"))
                    if not r_text and item.get("summary"):
                        r_text = _extract_responses_text_blocks(item.get("summary"))
                    if r_text:
                        pending_reasoning.append(r_text)

                elif itype in ("function_call", "tool_call"):
                    _flush_reasoning()
                    call_id = str(item.get("call_id") or item.get("id") or f"call_{idx}")
                    fn_obj = item.get("function") if isinstance(item.get("function"), dict) else {}
                    name = str(item.get("name") or fn_obj.get("name") or "").strip()
                    if not name:
                        raise ValueError(f"input[{idx}] function_call requires 'name'")
                    raw_args = item.get("arguments") if "arguments" in item else fn_obj.get("arguments", "{}")
                    if isinstance(raw_args, (dict, list)):
                        args_str = json.dumps(raw_args, ensure_ascii=False)
                    elif raw_args is None:
                        args_str = "{}"
                    else:
                        args_str = str(raw_args)

                    if last_assistant_idx is None or last_assistant_idx != len(messages) - 1:
                        messages.append({"role": "assistant", "content": ""})
                        last_assistant_idx = len(messages) - 1
                    calls = messages[last_assistant_idx].setdefault("tool_calls", [])
                    calls.append({
                        "id": call_id,
                        "type": "function",
                        "function": {"name": name, "arguments": args_str},
                    })

                elif itype in ("function_call_output", "tool_result"):
                    _flush_reasoning()
                    call_id = str(item.get("call_id") or item.get("tool_call_id") or "").strip()
                    if not call_id:
                        raise ValueError(f"input[{idx}] function_call_output requires 'call_id'")
                    raw_out = item.get("output") if "output" in item else item.get("content", "")
                    if isinstance(raw_out, list):
                        out_str = _extract_responses_text_blocks(raw_out, sep="\n")
                    elif isinstance(raw_out, dict):
                        out_str = json.dumps(raw_out, ensure_ascii=False)
                    elif raw_out is None:
                        out_str = ""
                    else:
                        out_str = str(raw_out)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": call_id,
                        "content": out_str,
                    })
                    last_assistant_idx = None

                elif itype == "item_reference":
                    raise ValueError(
                        "stateful item_reference is not supported when store=false; replay full items in input"
                    )
                else:
                    raise ValueError(f"unsupported input item type '{itype}'")

            _flush_reasoning()
        else:
            raise ValueError("field 'input' must be a string or an array of items")
    elif isinstance(payload.get("messages"), list):
        messages.extend(payload["messages"])
    elif not messages:
        raise ValueError("field 'input' is required")

    chat_req: dict[str, Any] = {
        "messages": messages,
        "stream": bool(payload.get("stream", False)),
    }
    if "model" in payload and payload["model"] is not None:
        chat_req["model"] = payload["model"]
    if mot is not None:
        chat_req["max_tokens"] = mot

    if "tools" in payload and payload["tools"] is not None:
        converted_tools = _convert_responses_tools(payload["tools"])
        if converted_tools:
            chat_req["tools"] = converted_tools
            tc = _convert_responses_tool_choice(payload.get("tool_choice"))
            if tc is not None:
                chat_req["tool_choice"] = tc
    elif "tool_choice" in payload and payload["tool_choice"] is not None:
        chat_req["tool_choice"] = _convert_responses_tool_choice(payload["tool_choice"])

    resp_fmt = _convert_responses_text_format(payload.get("text"))
    if resp_fmt is not None:
        chat_req["response_format"] = resp_fmt

    # Nota su `reasoning`: client come go-bot inviano sempre `reasoning: {"effort": "medium"}`
    # di default anche quando passano tool. Lasciamo quindi la decisione a `_decide_thinking`
    # del CP (che spegne il thinking quando ci sono tool), rispettando `think` esplicito
    # o `effort == "none"`.
    if isinstance(payload.get("think"), bool):
        chat_req["think"] = payload["think"]
    elif isinstance(payload.get("reasoning"), dict):
        effort = str(payload["reasoning"].get("effort") or "").strip().lower()
        if effort in ("none", "off", "disabled"):
            chat_req["think"] = False

    for passthrough_key in ("temperature", "top_p", "surface", "hyperspace_skills", "options"):
        if passthrough_key in payload and payload[passthrough_key] is not None:
            chat_req[passthrough_key] = payload[passthrough_key]

    return chat_req


# ── Traduzione Risposta: Chat Completions -> OpenAI Responses ────────────────


def _normalize_responses_error(payload: Any, status_code: int) -> dict[str, Any]:
    if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
        err = dict(payload["error"])
        err_type = str(err.get("type") or err.get("code") or "server_error")
        err_code = str(err.get("code") or err_type)
        err_msg = str(err.get("message") or f"HTTP {status_code}")
        out = {"message": err_msg, "type": err_type, "code": err_code}
        if "param" in err:
            out["param"] = err["param"]
        return {"error": out}
    if isinstance(payload, dict) and payload.get("error"):
        msg = str(payload["error"])
    else:
        msg = f"Control Plane returned HTTP {status_code}"
    code = "invalid_request_error" if status_code == 400 else "server_error"
    return {"error": {"message": msg, "type": code, "code": code}}


def _convert_usage(raw_usage: Any) -> dict[str, Any]:
    u = raw_usage if isinstance(raw_usage, dict) else {}
    in_tok = int(u.get("prompt_tokens") or u.get("input_tokens") or 0)
    out_tok = int(u.get("completion_tokens") or u.get("output_tokens") or 0)
    tot_tok = int(u.get("total_tokens") or (in_tok + out_tok))
    cached = int(((u.get("prompt_tokens_details") or u.get("input_tokens_details") or {}).get("cached_tokens")) or 0)
    reason = int(((u.get("completion_tokens_details") or u.get("output_tokens_details") or {}).get("reasoning_tokens")) or 0)
    return {
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": tot_tok,
        "input_tokens_details": {"cached_tokens": cached},
        "output_tokens_details": {"reasoning_tokens": reason},
    }


def chat_to_responses_object(
    chat_json: Any,
    fallback_model: str = "",
    response_id: str = "",
) -> dict[str, Any]:
    """Converte un JSON `chat.completion` in un oggetto `response` di `/v1/responses`."""
    data = chat_json if isinstance(chat_json, dict) else {}
    raw_id = str(response_id or data.get("id") or uuid.uuid4().hex[:12])
    clean_suffix = raw_id.removeprefix("resp_").removeprefix("chatcmpl-") or uuid.uuid4().hex[:8]
    resp_id = raw_id if raw_id.startswith("resp_") else f"resp_{clean_suffix}"
    created_at = int(data.get("created") or time.time())
    model = str(data.get("model") or fallback_model or "")

    choices = data.get("choices") if isinstance(data.get("choices"), list) else []
    first = choices[0] if choices and isinstance(choices[0], dict) else {}
    msg = first.get("message") if isinstance(first.get("message"), dict) else {}
    finish_reason = str(first.get("finish_reason") or "stop")

    if finish_reason == "length":
        status = "incomplete"
        incomplete_details: dict[str, str] | None = {"reason": "max_output_tokens"}
    elif finish_reason == "content_filter":
        status = "incomplete"
        incomplete_details = {"reason": "content_filter"}
    else:
        status = "completed"
        incomplete_details = None

    reasoning_text = str(msg.get("reasoning") or msg.get("reasoning_content") or "")
    raw_content = msg.get("content")
    content_text = "" if raw_content is None else str(raw_content)
    tool_calls = cp_chat._tool_calls_passthrough(data)

    # Se il modello ha messo il testo solo in `reasoning` senza `content` né `tool_calls`
    # (caso modello non thinking-only con `think=false`), promuoviamo in `content_text`
    # così il client riceve un messaggio leggibile.
    if not content_text and reasoning_text and not tool_calls and not cp_chat._model_thinking_only(model):
        content_text = reasoning_text
        reasoning_text = ""

    output: list[dict[str, Any]] = []
    if reasoning_text and reasoning_text != content_text:
        output.append({
            "id": f"rs_{clean_suffix}",
            "type": "reasoning",
            "status": "completed",
            "content": [{"type": "reasoning_text", "text": reasoning_text}],
            "summary": [],
        })

    if content_text != "" or (not tool_calls and not output):
        output.append({
            "id": f"msg_{clean_suffix}",
            "type": "message",
            "status": "completed",
            "role": "assistant",
            "content": [{"type": "output_text", "text": content_text, "annotations": []}],
        })

    for idx, tc in enumerate(tool_calls):
        fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
        call_id = str(tc.get("id") or f"call_{clean_suffix}_{idx}")
        raw_args = fn.get("arguments")
        if isinstance(raw_args, (dict, list)):
            args_str = json.dumps(raw_args, ensure_ascii=False)
        elif raw_args is None:
            args_str = "{}"
        else:
            args_str = str(raw_args)
        output.append({
            "id": f"fc_{clean_suffix}_{idx}",
            "type": "function_call",
            "status": "completed",
            "call_id": call_id,
            "name": str(fn.get("name") or tc.get("name") or ""),
            "arguments": args_str,
        })

    return {
        "id": resp_id,
        "object": "response",
        "created_at": created_at,
        "status": status,
        "error": None,
        "incomplete_details": incomplete_details,
        "model": model,
        "output": output,
        "output_text": content_text,
        "usage": _convert_usage(data.get("usage")),
    }


# ── Traduzione Streaming SSE: Chat Completions SSE -> Responses SSE ──────────


def _format_responses_sse(event_type: str, payload: dict[str, Any]) -> bytes:
    encoded = json.dumps(payload, ensure_ascii=False)
    return f"event: {event_type}\ndata: {encoded}\n\n".encode("utf-8")


def chat_sse_to_responses_sse(
    raw_chunks: Iterable[bytes | str],
    fallback_model: str = "",
    response_id: str = "",
) -> Iterator[bytes]:
    """Converte uno stream SSE di `/v1/chat/completions` nello stream SSE di `/v1/responses`."""
    suffix = (response_id.removeprefix("resp_") if response_id else uuid.uuid4().hex[:12]) or uuid.uuid4().hex[:8]
    resp_id = f"resp_{suffix}"
    created_at = int(time.time())
    resolved_model = fallback_model
    seq = 0

    def _next_seq() -> int:
        nonlocal seq
        current = seq
        seq += 1
        return current

    yield _format_responses_sse("response.created", {
        "type": "response.created",
        "sequence_number": _next_seq(),
        "response": {
            "id": resp_id,
            "object": "response",
            "created_at": created_at,
            "status": "in_progress",
            "error": None,
            "incomplete_details": None,
            "model": resolved_model,
            "output": [],
        },
    })

    next_output_idx = 0
    rs_idx: int | None = None
    rs_closed = False
    rs_id = f"rs_{suffix}"
    reasoning_parts: list[str] = []

    msg_idx: int | None = None
    msg_closed = False
    msg_id = f"msg_{suffix}"
    text_parts: list[str] = []

    fc_states: dict[int, dict[str, Any]] = {}
    ordered_fc_keys: list[int] = []
    completed_items: dict[int, dict[str, Any]] = {}
    last_finish_reason = "stop"
    raw_usage: dict[str, Any] = {}

    def _close_reasoning() -> Iterator[bytes]:
        nonlocal rs_closed
        if rs_idx is not None and not rs_closed:
            rs_closed = True
            full_r = "".join(reasoning_parts)
            item = {
                "id": rs_id,
                "type": "reasoning",
                "status": "completed",
                "content": [{"type": "reasoning_text", "text": full_r}],
                "summary": [],
            }
            completed_items[rs_idx] = item
            yield _format_responses_sse("response.output_item.done", {
                "type": "response.output_item.done",
                "sequence_number": _next_seq(),
                "output_index": rs_idx,
                "item": item,
            })

    def _open_message() -> Iterator[bytes]:
        nonlocal msg_idx, next_output_idx
        if msg_idx is None:
            yield from _close_reasoning()
            msg_idx = next_output_idx
            next_output_idx += 1
            yield _format_responses_sse("response.output_item.added", {
                "type": "response.output_item.added",
                "sequence_number": _next_seq(),
                "output_index": msg_idx,
                "item": {
                    "id": msg_id,
                    "type": "message",
                    "status": "in_progress",
                    "role": "assistant",
                    "content": [],
                },
            })
            yield _format_responses_sse("response.content_part.added", {
                "type": "response.content_part.added",
                "sequence_number": _next_seq(),
                "output_index": msg_idx,
                "content_index": 0,
                "item_id": msg_id,
                "part": {"type": "output_text", "text": "", "annotations": []},
            })

    def _close_message() -> Iterator[bytes]:
        nonlocal msg_closed
        if msg_idx is not None and not msg_closed:
            msg_closed = True
            full_t = "".join(text_parts)
            yield _format_responses_sse("response.output_text.done", {
                "type": "response.output_text.done",
                "sequence_number": _next_seq(),
                "output_index": msg_idx,
                "content_index": 0,
                "item_id": msg_id,
                "text": full_t,
            })
            part = {"type": "output_text", "text": full_t, "annotations": []}
            yield _format_responses_sse("response.content_part.done", {
                "type": "response.content_part.done",
                "sequence_number": _next_seq(),
                "output_index": msg_idx,
                "content_index": 0,
                "item_id": msg_id,
                "part": part,
            })
            item = {
                "id": msg_id,
                "type": "message",
                "status": "completed",
                "role": "assistant",
                "content": [part],
            }
            completed_items[msg_idx] = item
            yield _format_responses_sse("response.output_item.done", {
                "type": "response.output_item.done",
                "sequence_number": _next_seq(),
                "output_index": msg_idx,
                "item": item,
            })

    buffer = ""
    data_lines: list[str] = []
    done_seen = False

    def _process_data_frame(raw_payload: str) -> Iterator[bytes]:
        nonlocal done_seen, resolved_model, rs_idx, next_output_idx, last_finish_reason, raw_usage
        if raw_payload == "[DONE]":
            done_seen = True
            return
        try:
            frame = json.loads(raw_payload)
        except Exception:
            return
        if not isinstance(frame, dict):
            return

        if "error" in frame and not frame.get("choices"):
            norm_err = _normalize_responses_error(frame, 500)["error"]
            yield _format_responses_sse("error", {
                "type": "error",
                "sequence_number": _next_seq(),
                "code": norm_err["code"],
                "message": norm_err["message"],
            })
            done_seen = True
            return

        if frame.get("model"):
            resolved_model = str(frame["model"])
        if isinstance(frame.get("usage"), dict):
            raw_usage = frame["usage"]

        choices = frame.get("choices") if isinstance(frame.get("choices"), list) else []
        if not choices or not isinstance(choices[0], dict):
            return
        choice = choices[0]
        if choice.get("finish_reason"):
            last_finish_reason = str(choice["finish_reason"])

        delta = choice.get("delta") if isinstance(choice.get("delta"), dict) else (
            choice.get("message") if isinstance(choice.get("message"), dict) else {}
        )

        r_piece = delta.get("reasoning") or delta.get("reasoning_content")
        if isinstance(r_piece, str) and r_piece != "" and msg_idx is None and not fc_states:
            if rs_idx is None:
                rs_idx = next_output_idx
                next_output_idx += 1
                yield _format_responses_sse("response.output_item.added", {
                    "type": "response.output_item.added",
                    "sequence_number": _next_seq(),
                    "output_index": rs_idx,
                    "item": {
                        "id": rs_id,
                        "type": "reasoning",
                        "status": "in_progress",
                        "content": [],
                        "summary": [],
                    },
                })
            reasoning_parts.append(r_piece)
            yield _format_responses_sse("response.reasoning_text.delta", {
                "type": "response.reasoning_text.delta",
                "sequence_number": _next_seq(),
                "output_index": rs_idx,
                "content_index": 0,
                "item_id": rs_id,
                "delta": r_piece,
            })

        c_piece = delta.get("content")
        if isinstance(c_piece, str) and c_piece != "":
            yield from _open_message()
            text_parts.append(c_piece)
            yield _format_responses_sse("response.output_text.delta", {
                "type": "response.output_text.delta",
                "sequence_number": _next_seq(),
                "output_index": msg_idx,
                "content_index": 0,
                "item_id": msg_id,
                "delta": c_piece,
            })

        tc_list = delta.get("tool_calls")
        if isinstance(tc_list, list):
            for pos, tc in enumerate(tc_list):
                if not isinstance(tc, dict):
                    continue
                tc_key = int(tc.get("index", pos))
                fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
                if tc_key not in fc_states:
                    yield from _close_reasoning()
                    yield from _close_message()
                    out_idx = next_output_idx
                    next_output_idx += 1
                    fc_id = f"fc_{suffix}_{tc_key}"
                    call_id = str(tc.get("id") or f"call_{suffix}_{tc_key}")
                    fn_name = str(fn.get("name") or tc.get("name") or "")
                    fc_states[tc_key] = {
                        "output_index": out_idx,
                        "item_id": fc_id,
                        "call_id": call_id,
                        "name": fn_name,
                        "args": [],
                    }
                    ordered_fc_keys.append(tc_key)
                    yield _format_responses_sse("response.output_item.added", {
                        "type": "response.output_item.added",
                        "sequence_number": _next_seq(),
                        "output_index": out_idx,
                        "item": {
                            "id": fc_id,
                            "type": "function_call",
                            "status": "in_progress",
                            "call_id": call_id,
                            "name": fn_name,
                            "arguments": "",
                        },
                    })
                state = fc_states[tc_key]
                if tc.get("id"):
                    state["call_id"] = str(tc["id"])
                if fn.get("name"):
                    state["name"] = str(fn["name"])
                args_delta = fn.get("arguments")
                if isinstance(args_delta, (dict, list)):
                    args_delta = json.dumps(args_delta, ensure_ascii=False)
                if isinstance(args_delta, str) and args_delta != "":
                    state["args"].append(args_delta)
                    yield _format_responses_sse("response.function_call_arguments.delta", {
                        "type": "response.function_call_arguments.delta",
                        "sequence_number": _next_seq(),
                        "output_index": state["output_index"],
                        "item_id": state["item_id"],
                        "delta": args_delta,
                    })

    for raw_chunk in raw_chunks:
        if not raw_chunk:
            continue
        text_chunk = raw_chunk.decode("utf-8", errors="replace") if isinstance(raw_chunk, bytes) else str(raw_chunk)
        buffer += text_chunk
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            line = line.rstrip("\r")
            if line == "":
                if data_lines:
                    joined = "\n".join(data_lines)
                    data_lines.clear()
                    for out_ev in _process_data_frame(joined):
                        yield out_ev
                        if out_ev.startswith(b"event: error\n"):
                            return
                    if done_seen:
                        break
                continue
            if line.startswith(":"):
                continue
            if line.startswith("data:"):
                val = line[5:]
                if val.startswith(" "):
                    val = val[1:]
                data_lines.append(val)
        if done_seen:
            break

    if not done_seen and data_lines:
        joined = "\n".join(data_lines)
        data_lines.clear()
        for out_ev in _process_data_frame(joined):
            yield out_ev
            if out_ev.startswith(b"event: error\n"):
                return

    # Fallback testo vuoto con solo reasoning su modelli non thinking-only
    if (
        msg_idx is None
        and not fc_states
        and reasoning_parts
        and not cp_chat._model_thinking_only(resolved_model)
    ):
        promoted = "".join(reasoning_parts)
        yield from _open_message()
        text_parts.append(promoted)
        yield _format_responses_sse("response.output_text.delta", {
            "type": "response.output_text.delta",
            "sequence_number": _next_seq(),
            "output_index": msg_idx,
            "content_index": 0,
            "item_id": msg_id,
            "delta": promoted,
        })

    if msg_idx is None and rs_idx is None and not fc_states:
        yield from _open_message()

    yield from _close_reasoning()
    yield from _close_message()

    for tc_key in ordered_fc_keys:
        st = fc_states[tc_key]
        full_args = "".join(st["args"]) or "{}"
        yield _format_responses_sse("response.function_call_arguments.done", {
            "type": "response.function_call_arguments.done",
            "sequence_number": _next_seq(),
            "output_index": st["output_index"],
            "item_id": st["item_id"],
            "arguments": full_args,
        })
        fc_item = {
            "id": st["item_id"],
            "type": "function_call",
            "status": "completed",
            "call_id": st["call_id"],
            "name": st["name"],
            "arguments": full_args,
        }
        completed_items[st["output_index"]] = fc_item
        yield _format_responses_sse("response.output_item.done", {
            "type": "response.output_item.done",
            "sequence_number": _next_seq(),
            "output_index": st["output_index"],
            "item": fc_item,
        })

    if last_finish_reason == "length":
        status = "incomplete"
        incomplete_details: dict[str, str] | None = {"reason": "max_output_tokens"}
        terminal_event = "response.incomplete"
    elif last_finish_reason == "content_filter":
        status = "incomplete"
        incomplete_details = {"reason": "content_filter"}
        terminal_event = "response.incomplete"
    else:
        status = "completed"
        incomplete_details = None
        terminal_event = "response.completed"

    ordered_output = [completed_items[k] for k in sorted(completed_items.keys())]
    final_response = {
        "id": resp_id,
        "object": "response",
        "created_at": created_at,
        "status": status,
        "error": None,
        "incomplete_details": incomplete_details,
        "model": resolved_model,
        "output": ordered_output,
        "output_text": "".join(text_parts),
        "usage": _convert_usage(raw_usage),
    }
    yield _format_responses_sse(terminal_event, {
        "type": terminal_event,
        "sequence_number": _next_seq(),
        "response": final_response,
    })


# ── Rotta Flask `/v1/responses` ───────────────────────────────────────────────


def _preflight_chat_request(chat_payload: dict[str, Any]) -> tuple[int, dict[str, Any]] | None:
    """Valida skill e modello prima di aprire uno stream HTTP 200."""
    ctx = getattr(cp_chat, "_contesto", None)
    if ctx is not None and getattr(ctx, "forge_read_skill", None) is not None:
        try:
            attach_skills(dict(chat_payload), ctx.forge_read_skill)
        except (ValueError, OSError, TypeError) as exc:
            return 400, _normalize_responses_error(
                {"error": {"message": str(exc), "type": "invalid_request_error"}}, 400
            )

    if "model" in chat_payload and chat_payload.get("model") is not None:
        raw_model = str(chat_payload["model"])
        omniroute_direct = (
            raw_model == cp_chat.OMNIROUTE_MODEL_ID
            or raw_model in ("🌐 OmniRoute", "OmniRoute", "omniroute")
            or raw_model.startswith("🌐 OmniRoute")
            or raw_model.startswith("ext:")
            or raw_model.startswith("groq:")
        )
        if omniroute_direct:
            clean = cp_chat.OMNIROUTE_MODEL
        else:
            stripped = (
                raw_model[len(cp_chat.MESH_MODEL_ICON):]
                if raw_model.startswith(cp_chat.MESH_MODEL_ICON)
                else raw_model
            )
            clean, _ = cp_chat._parse_model_node_ref(stripped)
        validator = getattr(cp_chat, "_resolve_and_validate_model", None)
        if callable(validator):
            ok, _ = validator(raw_model, clean, omniroute_direct)
            if not ok:
                return 404, {
                    "error": {
                        "message": f"model '{raw_model}' not found",
                        "type": "model_not_found",
                        "param": "model",
                        "code": "model_not_found",
                    }
                }
    return None


@_bp_responses.route("/v1/responses", methods=["POST", "OPTIONS"])
def v1_responses():
    if request.method == "OPTIONS":
        return "", 204

    raw_payload = request.get_json(force=True, silent=True)
    if raw_payload is None:
        return jsonify(_normalize_responses_error(
            {"error": {"message": "invalid or empty JSON body", "type": "invalid_request_error"}},
            400,
        )), 400

    try:
        chat_payload = responses_to_chat_request(raw_payload)
    except ValueError as exc:
        return jsonify(_normalize_responses_error(
            {"error": {"message": str(exc), "type": "invalid_request_error"}},
            400,
        )), 400

    preflight_err = _preflight_chat_request(chat_payload)
    if preflight_err is not None:
        code, body = preflight_err
        return jsonify(body), code

    forward_headers = [
        (k, v) for k, v in request.headers.items()
        if k.lower() not in ("content-length", "content-type", "host")
    ]
    environ_overrides: dict[str, Any] = {}
    if request.environ.get("hyperspace.skip_local_ollama"):
        environ_overrides["hyperspace.skip_local_ollama"] = True

    ctx = getattr(cp_chat, "_contesto", None)
    default_model = (
        ((getattr(ctx, "advanced_config", None) or {}).get("ollama") or {}).get("defaultModel")
        or cp_chat.DEFAULT_MODEL
    )
    fallback_model = str(chat_payload.get("model") or default_model or "")

    if chat_payload.get("stream"):
        app_obj = current_app._get_current_object()

        def _responses_stream() -> Iterator[bytes]:
            with app_obj.test_request_context(
                "/v1/chat/completions",
                method="POST",
                json=chat_payload,
                headers=forward_headers,
                environ_base=environ_overrides,
            ):
                inner_resp = app_obj.make_response(cp_chat.v1_chat_completions())
                if inner_resp.status_code >= 400:
                    err_json = inner_resp.get_json(silent=True)
                    norm_err = _normalize_responses_error(err_json, inner_resp.status_code)["error"]
                    yield _format_responses_sse("error", {
                        "type": "error",
                        "sequence_number": 0,
                        "code": norm_err["code"],
                        "message": norm_err["message"],
                    })
                    return
                try:
                    yield from chat_sse_to_responses_sse(
                        inner_resp.response,
                        fallback_model=fallback_model,
                    )
                finally:
                    inner_resp.close()

        return Response(stream_with_context(_responses_stream()), headers=_sse_headers())

    with current_app.test_request_context(
        "/v1/chat/completions",
        method="POST",
        json=chat_payload,
        headers=forward_headers,
        environ_base=environ_overrides,
    ):
        inner_resp = current_app.make_response(cp_chat.v1_chat_completions())
        status_code = inner_resp.status_code
        chat_json = inner_resp.get_json(silent=True)

    if status_code >= 400 or (isinstance(chat_json, dict) and "error" in chat_json):
        http_status = status_code if status_code >= 400 else 502
        return jsonify(_normalize_responses_error(chat_json, http_status)), http_status

    return jsonify(chat_to_responses_object(chat_json, fallback_model=fallback_model)), 200
