"""LLM-assisted, source-grounded report drafting (Phase 5).

The model never sees free-form context. It receives a numbered list of facts
drawn from one saved result: summary values (S), result rows (R), processing
methods (M), validation notes (V), retrieved literature (C) and literature
comparisons (L). It must return JSON sentences, each listing the fact IDs it
relies on. The server then drops any sentence without sources or with a
source that was not provided, so "no sentence without a source" is enforced
in code, not only asked for in the prompt.
"""

from __future__ import annotations

import json
import math
from typing import Any, Callable

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from backend.ai_credits import CreditLedger, credit_account
from backend.llm import (
    LLMRefused,
    LLMUnavailable,
    configured_model,
    estimate_max_cost_usd,
    get_llm_client,
    llm_enabled,
    max_output_tokens,
    monthly_budget_usd,
)
from backend.plans import request_plan_state
from backend.principal import get_request_principal
from backend.store import ProjectStore

MAX_ROWS = 12
MAX_VALIDATION_NOTES = 6
MAX_CITATIONS = 10

SYSTEM_PROMPT = """You draft the Results and Discussion text of a materials-characterization report.

You receive a numbered list of facts about one analysed sample: computed summary values (S), result rows such as peaks or reflections (R), processing methods (M), validation notes (V), retrieved literature (C) and comparisons between the result and that literature (L).

Write only what these facts support. Every sentence lists the IDs of the facts it relies on; do not write a sentence that no fact supports. Do not add values, peak assignments, mechanisms, material identities or references that are not in the facts. Cite literature only through its C or L IDs.

Where the facts leave something open, such as a missing heating rate, an unconfirmed signal unit or a validation warning, state the limitation plainly instead of filling the gap. Keep numbers as given, with their units, rounded to a sensible precision.

Write 4 to 10 sentences of flowing scientific prose in the language the user asks for."""

OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "sentences": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "sources": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["text", "sources"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["sentences"],
    "additionalProperties": False,
}

LANGUAGES = {"en": "English", "tr": "Turkish"}


def _fmt(value: Any) -> str | None:
    if value is None or value == "" or isinstance(value, (dict, list)):
        return None
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return f"{value:.4g}"
    return str(value)


def _pairs(mapping: dict[str, Any], skip: set[str] = frozenset()) -> str:
    parts = []
    for key, value in mapping.items():
        if key in skip:
            continue
        text = _fmt(value)
        if text is not None:
            parts.append(f"{key.replace('_', ' ')}: {text}")
    return "; ".join(parts)


def build_facts(record: dict[str, Any]) -> list[dict[str, str]]:
    """Numbered facts from one saved result record."""
    facts: list[dict[str, str]] = []

    def add(prefix: str, text: str) -> None:
        if text:
            count = sum(1 for f in facts if f["id"].startswith(prefix)) + 1
            facts.append({"id": f"{prefix}{count}", "text": text})

    add("S", f"analysis type: {record.get('analysis_type') or 'unknown'}")
    summary = record.get("summary") or {}
    if isinstance(summary, dict):
        add("S", _pairs(summary))
    for row in (record.get("rows") or [])[:MAX_ROWS]:
        if isinstance(row, dict):
            add("R", _pairs(row, skip={"integration_bounds", "integration_baseline"}))

    methodology = ((record.get("scientific_context") or {}).get("methodology") or {})
    pipeline = methodology.get("signal_pipeline") if isinstance(methodology, dict) else None
    if isinstance(pipeline, dict):
        for step, config in pipeline.items():
            if isinstance(config, dict):
                add("M", f"{step}: {_pairs(config)}")

    validation = record.get("validation") or {}
    if isinstance(validation, dict):
        if validation.get("status"):
            add("V", f"validation status: {validation['status']}")
        for note in list(validation.get("issues") or [])[:MAX_VALIDATION_NOTES]:
            add("V", f"issue: {note}")
        for note in list(validation.get("warnings") or [])[:MAX_VALIDATION_NOTES]:
            add("V", f"warning: {note}")

    for citation in (record.get("citations") or [])[:MAX_CITATIONS]:
        if not isinstance(citation, dict):
            continue
        authors = ", ".join((citation.get("authors") or [])[:3])
        bits = [citation.get("title"), authors, citation.get("journal"), _fmt(citation.get("year"))]
        doi = citation.get("doi")
        text = ". ".join(str(b) for b in bits if b)
        if doi:
            text += f". DOI {doi}"
        add("C", text)
    for comparison in (record.get("literature_comparisons") or [])[:MAX_CITATIONS]:
        if isinstance(comparison, dict):
            add("L", _pairs(comparison, skip={"citation_ids", "evidence", "provenance"}))
    return facts


def validate_sentences(data: dict[str, Any], fact_ids: set[str]) -> tuple[list[dict[str, Any]], int]:
    """Keep sentences whose sources are non-empty and all provided."""
    kept: list[dict[str, Any]] = []
    dropped = 0
    for item in (data or {}).get("sentences") or []:
        if not isinstance(item, dict):
            dropped += 1
            continue
        text = str(item.get("text") or "").strip()
        sources = [str(s).strip() for s in (item.get("sources") or []) if str(s).strip()]
        if not text or not sources or any(s not in fact_ids for s in sources):
            dropped += 1
            continue
        kept.append({"text": text, "sources": sources})
    return kept, dropped


def build_user_message(facts: list[dict[str, str]], language: str) -> str:
    lines = "\n".join(f"{f['id']}: {f['text']}" for f in facts)
    return f"Facts:\n{lines}\n\nWrite the Results and Discussion text in {LANGUAGES.get(language, 'English')}."


class AIDraftRequest(BaseModel):
    language: str = Field(default="en", pattern="^(en|tr)$")
    persist: bool = True


def register_ai_routes(
    app: FastAPI,
    *,
    project_store: ProjectStore,
    require_token: Callable[[str | None], None],
    add_history_event: Callable[..., Any],
) -> None:
    @app.post("/workspace/{project_id}/results/{result_id}/ai-draft", include_in_schema=False)
    def ai_draft(
        project_id: str,
        result_id: str,
        request: AIDraftRequest,
        x_ta_token: str | None = Header(default=None, alias="X-TA-Token"),
    ) -> dict[str, Any]:
        require_token(x_ta_token)
        state = project_store.get(project_id)
        if state is None:
            raise HTTPException(status_code=404, detail=f"Unknown project_id: {project_id}")
        record = (state.get("results") or {}).get(result_id)
        if not isinstance(record, dict):
            raise HTTPException(status_code=404, detail=f"Unknown result_id: {result_id}")

        plan_state = request_plan_state()
        if not llm_enabled():
            raise HTTPException(status_code=503, detail="AI-assisted reporting is not enabled.")

        facts = build_facts(record)
        if len(facts) < 2:
            raise HTTPException(status_code=400, detail="This result has too little data to draft from.")
        user_message = build_user_message(facts, request.language)
        estimate = estimate_max_cost_usd(configured_model(), len(SYSTEM_PROMPT) + len(user_message), max_output_tokens())

        principal = get_request_principal()
        user_id = principal.user_id if principal is not None else "u_local"
        ledger = CreditLedger()
        budget = monthly_budget_usd()
        if budget and ledger.org_spent_usd() + estimate > budget:
            raise HTTPException(status_code=503, detail="AI usage is paused for the rest of this month.")

        account = credit_account(plan_state or {}, user_id)
        try:
            result = get_llm_client().complete_json(
                system=SYSTEM_PROMPT, user=user_message, schema=OUTPUT_SCHEMA, max_tokens=max_output_tokens()
            )
        except LLMRefused as exc:
            refused = exc.args[0]
            ledger.record(account_id=account, user_id=user_id, purpose="report_draft_refused", result=refused)
            raise HTTPException(status_code=422, detail="The model declined to draft this section.") from exc
        except LLMUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        ledger.record(account_id=account, user_id=user_id, purpose="report_draft", result=result)
        fact_map = {f["id"]: f["text"] for f in facts}
        sentences, dropped = validate_sentences(result.data, set(fact_map))
        draft = {
            "language": request.language,
            "sentences": sentences,
            "dropped_unsupported": dropped,
            "facts": facts,
            "model": result.model,
            "cost_usd": result.cost_usd,
        }
        if request.persist and sentences:
            # Re-read after the model call so results saved meanwhile survive.
            with project_store.transaction(project_id):
                state = project_store.get(project_id)
                current = (state or {}).get("results", {}).get(result_id)
                if isinstance(current, dict):
                    record = dict(current)
                    record["ai_report_draft"] = draft
                    state["results"][result_id] = record
                    add_history_event(
                        state,
                        action="AI Draft Created",
                        details=f"{len(sentences)} grounded sentences ({dropped} unsupported dropped)",
                        dataset_key=record.get("dataset_key"),
                        result_id=result_id,
                    )
                    project_store.set(project_id, state)
        payload: dict[str, Any] = dict(draft)
        payload["draft_text"] = " ".join(s["text"] for s in sentences)
        return json.loads(json.dumps(payload, default=str))
