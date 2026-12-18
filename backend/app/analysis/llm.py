"""Window analyzer; all calls are provided by the injected provider."""
import re

import httpx
from pydantic import ValidationError

from app.analysis.prompts import PROMPT_VERSION, render_repair_messages, render_window_messages
from app.analysis.validate import SCHEMA, parse_findings
from app.providers.base import ProviderError


class InvalidModelOutput(ValueError):
    """Structured output remained invalid after its single repair attempt."""


def analyze_window(provider, doc, window, model: str, cache: dict, cancel, window_chars: int = 1500, max_findings: int = 4, num_predict: int = 600) -> tuple[list[dict], int]:
    blocks = {x["block"].id: x["block"] for x in window["blocks"]}
    key = __import__("hashlib").sha256(f"{model}:{PROMPT_VERSION}:{window_chars}:{max_findings}:{window['text']}".encode()).hexdigest()
    if key in cache: payload = cache[key]
    else:
        messages = render_window_messages(doc.document_type, window["section_path"], window["text"], max_findings)
        schema = {**SCHEMA, "properties": {**SCHEMA["properties"], "findings": {**SCHEMA["properties"]["findings"], "maxItems": max_findings}}}
        try:
            payload = provider.chat_json(messages, schema, {"num_ctx":4096,"num_predict":num_predict,"temperature":0})
        except (httpx.HTTPError, ProviderError) as exc:
            raise ProviderError("The model provider could not complete analysis.") from exc
        except (ValueError, TypeError) as exc:
            repair=[*messages,{"role":"user","content":f"Your previous response failed validation: {type(exc).__name__}. Return corrected JSON matching the schema."}]
            try: payload = provider.chat_json(repair, schema, {"num_ctx":4096,"num_predict":num_predict,"temperature":0})
            except (httpx.HTTPError, ProviderError) as retry: raise ProviderError("The model provider could not complete analysis.") from retry
            except (ValueError, TypeError) as retry: raise InvalidModelOutput("The model response remained invalid.") from retry
        cache[key] = payload
    try: findings, dropped = parse_findings(payload, blocks, max_findings)
    except (ValidationError, ValueError, TypeError) as exc:
        repair=render_repair_messages(str(exc))
        try: payload=provider.chat_json(repair,SCHEMA,{"num_ctx":4096,"num_predict":600,"temperature":0});findings,dropped=parse_findings(payload,blocks)
        except (httpx.HTTPError, ProviderError): raise
        except (ValidationError, ValueError, TypeError) as retry: raise InvalidModelOutput("The model returned invalid structured output twice.") from retry
    out = []
    for f in findings:
        b = blocks[f.excerpt_id]
        out.append({"schema_version":"1.0","id":"","source":"llm","rule_id":"LLM-A","category":f.category,"severity":f.severity,"title":f.title,"location":{"section_path":b.section_path,"page":b.page,"excerpt_id":b.id,"location_approximate":False},"related_excerpt_ids":[],"evidence":f.evidence,"issue":f.issue,"impact":f.impact,"question":f.question,"proposal":f.proposal.model_dump(),"assumptions":f.assumptions,"confidence":0.5,"status":"pending"})
    return out, dropped


def title_similarity(a: str,b: str) -> float:
    x,y=set(re.findall(r"\w+",a.lower())),set(re.findall(r"\w+",b.lower()))
    return len(x&y)/len(x|y) if x|y else 0
