"""
statement_ai.py — LLM helpers for importing bank statements.

Two narrow tasks, both OPTIONAL — if the LLM is down, misconfigured or returns
garbage, the import still works (rows just fall back to "Gastos varios" and
subscriptions to name matching). Nothing here ever touches amounts or dates:
the LLM only proposes labels (name + category) that the user reviews.

Both return `(result, error)`: `error` is None when everything worked, or a short
Spanish message for the user ("La API key de Gemini no es válida") so the UI can
warn that suggestions are missing instead of failing silently.

1. suggest_categories()       — merchant text → friendly name + category/subcategory.
                                The user's own past decisions are sent as examples
                                so the model learns the household's preferences.
2. suggest_subscription_links() — "Claude Pro" ↔ "ANTHROPIC CLAUDE SUB". Asked once:
                                when the user confirms the match, it's saved on the
                                subscription and never asked again.

Structured output (`with_structured_output`) makes the model return validated
Pydantic objects instead of free text we'd have to parse. Categories are sent
with short codes ("C3", "C3.2") instead of UUIDs — shorter prompts and the model
can't "almost" copy a UUID; any unknown code is simply discarded.
"""

from __future__ import annotations

import logging
from typing import Optional

from pydantic import BaseModel, Field

from agent.llm_factory import get_llm

logger = logging.getLogger(__name__)

# Keep each request small enough for reliable structured output
_BATCH_SIZE = 40
_MAX_EXAMPLES = 60


# ── Structured output schemas ─────────────────────────────────────────────────

class _MerchantSuggestion(BaseModel):
    merchant_id: int = Field(description="El número M del comercio en la lista")
    display_name: str = Field(description="Nombre corto y legible en español, ej. 'Café Juan Valdez'")
    category_code: str = Field(description="Código de categoría, ej. 'C3'")
    subcategory_code: Optional[str] = Field(None, description="Código de subcategoría, ej. 'C3.2', o null")


class _CategorizationResult(BaseModel):
    suggestions: list[_MerchantSuggestion]


class _SubscriptionLink(BaseModel):
    subscription_id: int = Field(description="El número S de la suscripción")
    merchant_id: Optional[int] = Field(None, description="El número M del comercio que la cobra, o null")


class _SubscriptionLinkResult(BaseModel):
    links: list[_SubscriptionLink]


def _friendly_error(exc: Exception) -> str:
    """Turn a provider/network exception into a short message for the user."""
    text = str(exc).lower()
    if "api key" in text or "api_key" in text or "permission" in text or "401" in text or "403" in text:
        return "La API key de Gemini no es válida o no tiene permisos."
    if "quota" in text or "resource_exhausted" in text or "429" in text or "rate" in text:
        return "Se agotó la cuota de Gemini por ahora."
    if "timeout" in text or "timed out" in text or "deadline" in text:
        return "Gemini tardó demasiado en responder."
    if "connect" in text or "network" in text or "unreachable" in text:
        return "No hubo conexión con el servicio de IA."
    return "El servicio de IA respondió con un error."


# ── Prompt helpers ────────────────────────────────────────────────────────────

def _category_catalog(categories: list[dict]) -> tuple[str, dict[str, tuple[str, str | None]]]:
    """Render active categories with short codes; return (text, code → (cat_id, sub_id))."""
    lines: list[str] = []
    codes: dict[str, tuple[str, str | None]] = {}
    for i, cat in enumerate(categories, start=1):
        code = f"C{i}"
        codes[code] = (cat["id"], None)
        lines.append(f"{code} {cat.get('icon', '')} {cat['name']}")
        active_subs = [s for s in (cat.get("subcategories") or []) if s.get("is_active", True)]
        for j, sub in enumerate(active_subs, start=1):
            sub_code = f"{code}.{j}"
            codes[sub_code] = (cat["id"], sub["id"])
            lines.append(f"   {sub_code} {sub['name']}")
    return "\n".join(lines), codes


def _format_amounts(amounts: list[int]) -> str:
    shown = ", ".join(f"${a:,}".replace(",", ".") for a in sorted(amounts)[:4])
    return shown + (f" (+{len(amounts) - 4})" if len(amounts) > 4 else "")


def _examples_text(examples: list[dict], categories: list[dict]) -> str:
    """The user's own past decisions, rendered as few-shot examples."""
    by_id = {c["id"]: c for c in categories}
    lines = []
    for ex in examples[:_MAX_EXAMPLES]:
        cat = by_id.get(ex.get("category_id"))
        if not cat:
            continue
        sub = next((s for s in cat.get("subcategories") or [] if s["id"] == ex.get("subcategory_id")), None)
        label = f"{cat['name']} › {sub['name']}" if sub else cat["name"]
        lines.append(f'- "{ex["pattern"]}" → "{ex.get("display_name") or ex["pattern"]}" · {label}')
    return "\n".join(lines)


# ── 1. Category suggestions ───────────────────────────────────────────────────

def suggest_categories(
    merchants: list[dict],
    categories: list[dict],
    user_examples: list[dict],
) -> tuple[dict[str, dict], str | None]:
    """
    merchants:     [{"key": "JUAN VALDEZ TORRE CENTRAL", "amounts": [21420, 11900]}]
    categories:    active categories with nested subcategories
    user_examples: merchant_rules rows with source='user' (the user's decisions)

    Returns ({merchant key: {"display_name", "category_id", "subcategory_id"}}, error).
    Merchants the model skipped or answered with invalid codes are left out.
    If some batches fail, the successful ones are still returned along with the error.
    """
    if not merchants or not categories:
        return {}, None

    catalog, codes = _category_catalog(categories)
    examples = _examples_text(user_examples, categories)
    results: dict[str, dict] = {}
    error: str | None = None

    try:
        llm = get_llm().with_structured_output(_CategorizationResult)
    except (ValueError, NotImplementedError) as exc:
        logger.warning("Statement AI disabled — could not build LLM: %s", exc)
        return {}, "La IA no está configurada en el servidor."

    for start in range(0, len(merchants), _BATCH_SIZE):
        batch = merchants[start:start + _BATCH_SIZE]
        listing = "\n".join(
            f"M{i} {m['key']}  (montos: {_format_amounts(m['amounts'])})"
            for i, m in enumerate(batch)
        )
        prompt = f"""Eres el asistente financiero de una pareja en Bogotá, Colombia.
Clasifica cada comercio de un extracto de tarjeta de crédito en UNA categoría
(y subcategoría si alguna encaja claramente) del catálogo, y dale un nombre corto y
legible en español (ej. "UBER RIDES" → "Uber", "CARULLA CASTILLA" → "Carulla").

Pistas: los montos están en pesos colombianos. Prefijos como PAYU, RAPYD o PWS son
pasarelas de pago, no el comercio. Si no hay forma razonable de saber qué es, usa la
categoría de gastos varios (o la más genérica del catálogo).

CATÁLOGO (usa exactamente estos códigos):
{catalog}

{"DECISIONES PREVIAS DEL USUARIO (respeta su criterio para comercios iguales o parecidos):" + chr(10) + examples if examples else ""}

COMERCIOS A CLASIFICAR:
{listing}

Responde una sugerencia por comercio, usando su número M."""

        try:
            answer: _CategorizationResult = llm.invoke(prompt)
        # The LLM is optional: any provider/network/validation error must degrade
        # gracefully to "no suggestion" instead of breaking the whole import.
        except Exception as exc:  # noqa: BLE001 — see comment above
            logger.warning("Statement AI categorization failed: %s", exc)
            error = _friendly_error(exc)
            continue

        for s in (answer.suggestions if answer else []):
            if not 0 <= s.merchant_id < len(batch):
                continue
            cat = codes.get(s.category_code.strip())
            if cat is None or cat[1] is not None:   # must be a CATEGORY code
                continue
            sub = codes.get((s.subcategory_code or "").strip())
            # Accept the subcategory only if it belongs to the chosen category
            sub_id = sub[1] if sub and sub[0] == cat[0] else None
            results[batch[s.merchant_id]["key"]] = {
                "display_name":   s.display_name.strip()[:80] or batch[s.merchant_id]["key"],
                "category_id":    cat[0],
                "subcategory_id": sub_id,
            }
    return results, error


# ── 2. Subscription ↔ statement merchant links ────────────────────────────────

def suggest_subscription_links(
    subscriptions: list[dict],
    merchants: list[dict],
) -> tuple[dict[str, str], str | None]:
    """
    subscriptions: [{"id", "name", "amount"}] without a saved statement_match
    merchants:     [{"key", "amounts"}]

    Returns ({subscription id: merchant key}, error) for the links the model is confident about.
    """
    if not subscriptions or not merchants:
        return {}, None

    subs_text = "\n".join(
        f"S{i} {s['name']} (aprox. ${s['amount']:,})".replace(",", ".")
        for i, s in enumerate(subscriptions)
    )
    merchants_text = "\n".join(
        f"M{i} {m['key']}  (montos: {_format_amounts(m['amounts'])})" for i, m in enumerate(merchants)
    )
    prompt = f"""Estas son suscripciones mensuales de una pareja en Colombia y los comercios
de su extracto de tarjeta de crédito. Para cada suscripción indica qué comercio la cobra.

Ten en cuenta que el banco usa el nombre legal o de facturación (ej. "Claude Pro" lo cobra
"ANTHROPIC CLAUDE SUB", "iCloud" lo cobra "APPLE.COM/BILL") y que los cobros en dólares
varían un poco con la tasa de cambio. Si no estás seguro, responde null. No inventes.

SUSCRIPCIONES:
{subs_text}

COMERCIOS:
{merchants_text}"""

    try:
        answer: _SubscriptionLinkResult = get_llm().with_structured_output(_SubscriptionLinkResult).invoke(prompt)
    # Optional helper — same graceful-degradation rule as suggest_categories()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Statement AI subscription linking failed: %s", exc)
        return {}, _friendly_error(exc)

    links: dict[str, str] = {}
    for link in (answer.links if answer else []):
        if link.merchant_id is None:
            continue
        if 0 <= link.subscription_id < len(subscriptions) and 0 <= link.merchant_id < len(merchants):
            links[subscriptions[link.subscription_id]["id"]] = merchants[link.merchant_id]["key"]
    return links, None
