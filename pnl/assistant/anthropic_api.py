"""The assistant's main model, called directly on the Claude API (Anthropic SDK, ANTHROPIC_API_KEY).

The loop in agent.py speaks Bedrock Converse shapes. This module translates in both directions so the
loop, the saved history and the Bedrock fallbacks stay exactly as they were:

  Converse messages + toolConfig  ->  Messages API request
  Messages API stream events      ->  Converse stream events ({'contentBlockStart': ...}, ...)

Thinking blocks (Claude's private reasoning) come back as {'anthropicBlock': {...}} so the loop can send
them back unchanged within the same question, as the API requires during tool use. They are never shown,
never saved, and stripped before a Bedrock fallback call.

A refusal before any output raises Refused, so the loop moves on to the Bedrock fallbacks.
"""
from __future__ import annotations

import json
import os

DEFAULT_MODEL = 'claude-opus-5-5'
MAX_TOKENS = 16000            # includes thinking, which is always on for this model
EFFORT = 'medium'             # chat answers over tool results; set ANTHROPIC_EFFORT to change
TIMEOUT_SECONDS = 120


class Refused(RuntimeError):
    """The model declined before writing anything; the next model in line should try."""


_client = None


def get_client():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic(timeout=TIMEOUT_SECONDS, max_retries=2)   # reads ANTHROPIC_API_KEY
    return _client


def set_client(client) -> None:
    global _client
    _client = client


def tools_from_converse(tool_config: dict) -> list[dict]:
    return [{'name': s['name'], 'description': s['description'], 'input_schema': s['inputSchema']['json']}
            for s in (t['toolSpec'] for t in tool_config['tools'])]


def messages_from_converse(messages: list[dict]) -> list[dict]:
    out = []
    for m in messages:
        blocks = []
        for b in m['content']:
            if 'text' in b:
                if b['text']:
                    blocks.append({'type': 'text', 'text': b['text']})
            elif 'toolUse' in b:
                tu = b['toolUse']
                blocks.append({'type': 'tool_use', 'id': tu['toolUseId'], 'name': tu['name'],
                               'input': tu['input'] if isinstance(tu['input'], dict) else {}})
            elif 'toolResult' in b:
                tr = b['toolResult']
                content = [{'type': 'text', 'text': json.dumps(c['json']) if 'json' in c else c.get('text', '')}
                           for c in tr['content']]
                blocks.append({'type': 'tool_result', 'tool_use_id': tr['toolUseId'], 'content': content,
                               'is_error': tr.get('status') == 'error'})
            elif 'anthropicBlock' in b:
                blocks.append(b['anthropicBlock'])
        if blocks:
            out.append({'role': m['role'], 'content': blocks})
    return out


def converse_stream(model: str, system: str, messages: list[dict], tool_config: dict):
    """Yields Converse-shaped events for one model call."""
    emitted = False
    with get_client().messages.stream(
        model=model,
        max_tokens=MAX_TOKENS,
        system=[{'type': 'text', 'text': system, 'cache_control': {'type': 'ephemeral'}}],   # caches tools + system
        tools=tools_from_converse(tool_config),
        messages=messages_from_converse(messages),
        output_config={'effort': os.environ.get('ANTHROPIC_EFFORT') or EFFORT},
    ) as stream:
        for ev in stream:
            if ev.type == 'content_block_start' and ev.content_block.type == 'tool_use':
                emitted = True
                yield {'contentBlockStart': {'start': {'toolUse': {'toolUseId': ev.content_block.id,
                                                                   'name': ev.content_block.name}}}}
            elif ev.type == 'content_block_delta':
                if ev.delta.type == 'text_delta':
                    emitted = True
                    yield {'contentBlockDelta': {'delta': {'text': ev.delta.text}}}
                elif ev.delta.type == 'input_json_delta':
                    yield {'contentBlockDelta': {'delta': {'toolUse': {'input': ev.delta.partial_json}}}}
            elif ev.type == 'content_block_stop':
                if ev.content_block.type in ('thinking', 'redacted_thinking'):
                    yield {'anthropicBlock': ev.content_block.to_dict()}
                else:
                    yield {'contentBlockStop': {}}
        msg = stream.get_final_message()
    if msg.stop_reason == 'refusal' and not emitted:
        category = getattr(msg.stop_details, 'category', None) if msg.stop_details else None
        raise Refused(f'{model} declined before answering (category {category}).')
    yield {'messageStop': {'stopReason': msg.stop_reason}}
    u = msg.usage
    yield {'metadata': {'usage': {
        'inputTokens': u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0),
        'outputTokens': u.output_tokens}}}
