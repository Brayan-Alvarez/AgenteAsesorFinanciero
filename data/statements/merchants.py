"""
merchants.py — Merchant name normalization + learned category rules lookup.

The same merchant shows up with small variations across statements:
"PAYU*NINTENDO ESHOP CO", "Juan Valdez Torre Central" vs "JUAN VALDEZ GRAN ESTACION 2".
`merchant_key()` reduces a raw description to a stable key, and that key is what
`merchant_rules.pattern` stores — so a rule learned once applies next month.

Rule priority (the user's decisions always win over the AI's):
    1. exact key, rule set by the user
    2. exact key, rule set by the AI
    3. "similar" key (same brand prefix), rule set by the user
    — (fresh AI suggestion goes here, decided in importer.py) —
    4. "similar" key, rule set by the AI
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# Payment processors that prefix the real merchant: "PAYU*NINTENDO" → "NINTENDO".
# Only these are stripped — for anything else the part before "*" IS the brand
# (e.g. "ANTHROPIC* CLAUDE SUB" must keep "ANTHROPIC").
_PROCESSOR_PREFIXES = {
    "PAYU", "PWS", "PWSCCO", "RAPYD", "CAC", "DLO", "DLOCAL", "EBANX", "MERCPAGO",
    "MERCADOPAGO", "PAYPAL", "BOLD", "WOMPI", "EPAYCO", "KUSHKI", "PAYMENTEZ", "STRIPE",
    "SQ", "TST", "SP",
}

# Descriptions that say nothing about the merchant. They never get a learned
# rule (the same text means a different purchase every time).
_GENERIC_KEYS = {
    "COMPRA NACIONAL", "COMPRA INTERNACIONAL", "COMPRA", "COMPRA EN COMERCIO",
    "PAGO", "ABONO", "AVANCE", "AVANCE NACIONAL",
}

# Words that don't identify a subscription by themselves ("Spotify Premium").
_WEAK_TOKENS = {"PLUS", "PRO", "PREMIUM", "APP", "SUB", "PLAN", "BASIC", "FAMILY", "FAMILIAR", "MENSUAL"}


def merchant_key(description: str) -> str:
    """Normalize a raw statement description into a stable merchant key."""
    text = unicodedata.normalize("NFKD", description).encode("ascii", "ignore").decode()
    text = text.upper().strip()

    prefix = re.match(r"^([A-Z0-9]+)\s*\*\s*(.+)$", text)
    if prefix and prefix.group(1) in _PROCESSOR_PREFIXES:
        text = prefix.group(2)

    text = text.replace("*", " ")
    text = re.sub(r"[^A-Z0-9./&+ ]", " ", text)   # keep "." and "/" for APPLE.COM/BILL
    return re.sub(r"\s+", " ", text).strip()


def is_generic(key: str) -> bool:
    """True for descriptions that don't identify a merchant (e.g. "COMPRA NACIONAL")."""
    return key in _GENERIC_KEYS


def pretty_name(key: str) -> str:
    """Readable default name for a transaction: "JUAN VALDEZ TORRE CENTRAL" → "Juan Valdez Torre Central"."""
    return " ".join(w.capitalize() if w.isalpha() else w for w in key.split()) or key


def strong_tokens(name: str) -> list[str]:
    """Distinctive words of a name, used to match subscriptions by name ("Claude Pro" → ["CLAUDE"])."""
    return [t for t in merchant_key(name).split() if len(t) >= 4 and t not in _WEAK_TOKENS]


def _brand(key: str) -> tuple[str, ...]:
    """First two words identify the brand ("JUAN VALDEZ ..."); a single word if that's all there is."""
    return tuple(key.split()[:2])


def is_similar(pattern: str, key: str) -> bool:
    """Same brand, different branch: "JUAN VALDEZ TORRE CENTRAL" ~ "JUAN VALDEZ GRAN ESTACION 2"."""
    if pattern == key:
        return False
    p_brand, k_brand = _brand(pattern), _brand(key)
    if len(p_brand) == 1:
        # One-word rules ("NETFLIX") only match when that word is long enough to be meaningful
        return len(p_brand[0]) >= 4 and k_brand[:1] == p_brand
    return p_brand == k_brand


@dataclass
class RuleMatch:
    rule: dict          # merchant_rules row
    kind: str           # "exact" | "similar"

    @property
    def source(self) -> str:
        """Label shown in the UI: user_rule · ai_rule · similar_rule."""
        if self.kind == "similar":
            return "similar_rule"
        return "user_rule" if self.rule.get("source") == "user" else "ai_rule"


def find_rule(key: str, rules: list[dict]) -> RuleMatch | None:
    """Best learned rule for a merchant key, honoring the priority described above."""
    if is_generic(key):
        return None

    exact = [r for r in rules if r["pattern"] == key]
    # Within the same tier, the most recently updated rule wins (latest decision)
    exact.sort(key=lambda r: (r.get("source") == "user", r.get("updated_at") or ""), reverse=True)
    if exact:
        return RuleMatch(exact[0], "exact")

    similar = [r for r in rules if is_similar(r["pattern"], key)]
    similar.sort(key=lambda r: (r.get("source") == "user", r.get("updated_at") or ""), reverse=True)
    if similar:
        return RuleMatch(similar[0], "similar")
    return None
