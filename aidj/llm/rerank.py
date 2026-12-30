"""Re-rank up to 30 pre-filtered candidates. The answer is a subset-permutation of the input only."""
from __future__ import annotations

from typing import Any, Iterable, Optional

from .client import GroundingError, LLMClient
from .library import view

MAX_CANDIDATES = 30
SYSTEM = (
    "You re-rank DJ track candidates that a deterministic optimiser already filtered. Order them "
    "best first for the next slot: good energy fit with the target, a natural flow from the current "
    "track (key, tempo, mood), and variety against what was just played. Use only hashes from the "
    "list, each at most once. Answer with JSON only.")


def rerank_detailed(candidates: Iterable[Any], context: Optional[dict[str, Any]] = None,
                    client: Optional[LLMClient] = None) -> tuple[list[str], str, Optional[str]]:
    """-> (ordered hashes, "llm" | "fallback", error). `context` may hold current (track or view),
    target_energy, block, played (titles). Candidates beyond 30 keep their order after the re-ranked ones."""
    cands = [view(c) for c in candidates]
    original = [c["hash"] for c in cands]
    head = cands[:MAX_CANDIDATES]
    hashes = [c["hash"] for c in head]
    if len(head) < 2 or client is None:
        return original, "fallback", "nothing to rank" if len(head) < 2 else "no client"
    ctx = context or {}
    cur = view(ctx["current"]) if ctx.get("current") is not None else None
    lines = [f"{c['hash']} | {c['title']} | {c['artist'] or '-'} | {c['category']} | E{c['energy']} | "
             f"{c['bpm']:g} bpm" for c in head]
    prompt = (f"Current track: {cur['title'] + ' (E%d, %g bpm)' % (cur['energy'], cur['bpm']) if cur else 'none'}\n"
              f"Target energy for the slot: {ctx.get('target_energy', 'unknown')}\n"
              f"Block: {ctx.get('block', 'unknown')}\nRecently played: {ctx.get('played') or 'none'}\n\n"
              "Candidates (hash | title | artist | category | energy | bpm):\n" + "\n".join(lines))
    schema = {"type": "object", "additionalProperties": False, "required": ["order"],
              "properties": {"order": {"type": "array", "items": {"type": "string", "enum": hashes}}}}

    def validate(out: dict) -> list[str]:
        order = out.get("order")
        if not isinstance(order, list) or not order:
            raise ValueError("no order")
        bad = [h for h in order if h not in hashes]
        if bad:
            raise GroundingError(f"hashes not in the candidate list: {bad}")
        if len(set(order)) != len(order):
            raise GroundingError("duplicate hashes")
        return order

    order, error = client.ask("rerank", prompt, SYSTEM, schema, validate, n=len(head))
    if order is None:
        return original, "fallback", error
    return order + [h for h in original if h not in order], "llm", None


def rerank(candidates: Iterable[Any], context: Optional[dict[str, Any]] = None,
           client: Optional[LLMClient] = None) -> list[str]:
    return rerank_detailed(candidates, context, client)[0]
