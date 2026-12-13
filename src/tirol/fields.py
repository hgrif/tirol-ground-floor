"""Address individual values in plan.json by a short reference string.

A reference is ``"<element id>:<dotted path>"``, e.g. ``"W_party:path.0.0"`` (x of the first path point of the party
wall), ``"O_front_door:x_range.1"`` or ``"R_living:ceiling_height"``. Integer path parts index into lists. The
pseudo-elements ``levels`` and ``meta`` address the top-level dicts of the same name.

An *expression* (``Expr``) is a list of terms, each either a number or ``(coefficient, reference)``; its value is the
sum. It is how measurement specs express "the party-wall face minus the reading" etc.
"""

from __future__ import annotations

import re
from typing import Any

ELEMENT_LISTS = ("walls", "rooms", "openings", "fixtures")
TOP_LEVEL = ("levels", "meta")
_INT_TOKEN = re.compile(r"-?\d+")

Expr = list  # list[float | tuple[float, str]]


class FieldError(KeyError):
    pass


def parse_ref(ref: str) -> tuple[str, list[str | int]]:
    eid, _, path = ref.partition(":")
    keys: list[str | int] = [int(k) if _INT_TOKEN.fullmatch(k) else k for k in path.split(".")] if path else []
    return eid, keys


def element(raw: dict, eid: str, *, create: bool = False) -> dict:
    if eid in TOP_LEVEL:
        if eid in raw:
            return raw[eid]
        if create:
            raw[eid] = {}
            return raw[eid]
        raise FieldError(f"unknown element {eid!r}")
    for lst in ELEMENT_LISTS:
        for el in raw.get(lst, []):
            if el["id"] == eid:
                return el
    raise FieldError(f"unknown element {eid!r}")


def has_element(raw: dict, eid: str) -> bool:
    try:
        element(raw, eid)
        return True
    except FieldError:
        return False


def get(raw: dict, ref: str, default: Any = FieldError) -> Any:
    eid, keys = parse_ref(ref)
    try:
        node: Any = element(raw, eid)
        for k in keys:
            node = node[k]
        return node
    except (KeyError, IndexError, TypeError) as e:
        if default is FieldError:
            raise FieldError(f"{ref}: {e}") from None
        return default


def set_(raw: dict, ref: str, value: Any) -> None:
    eid, keys = parse_ref(ref)
    if not keys:
        raise FieldError(f"{ref}: missing field path")
    try:
        node: Any = element(raw, eid, create=True)
        for k in keys[:-1]:
            node = node[k]
        node[keys[-1]] = value
    except (KeyError, IndexError, TypeError) as e:
        raise FieldError(f"{ref}: {e}") from None


def eval_expr(raw: dict, expr: Expr) -> float:
    total = 0.0
    for term in expr:
        if isinstance(term, (int, float)):
            total += term
        else:
            coef, ref = term
            total += coef * get(raw, ref)
    return total


def expr_refs(expr: Expr) -> list[str]:
    return [t[1] for t in expr if not isinstance(t, (int, float))]


def point_refs(raw: dict, eid: str) -> list[tuple[str, list[float]]]:
    """All (ref-prefix, point) pairs of an element's path/polygon, e.g. ('W_party:path.0', [5200, 8650])."""
    el = element(raw, eid)
    out = []
    for key in ("path", "polygon"):
        for i, p in enumerate(el.get(key, [])):
            out.append((f"{eid}:{key}.{i}", p))
    return out


def num(v: float) -> int:
    """Round to whole mm and store as int (tape precision)."""
    return round(v)
