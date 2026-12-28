"""M05 v27 — mobile control visibility under *supplied* viewport geometry.

DEV_CANDIDATE_ONLY.  Local, deterministic, stdlib-only.  No browser, no
screenshots, no device, no network, no production change, no product
qualification.  A static CSS rule is never device evidence: the static
preflight below only records which layout mechanisms the versioned
interface actually ships (``deploy/conversation/index.html``,
``deploy/conversation/style.css``) and can never produce a visibility
verdict.

What this module states
-----------------------
* :func:`parse_static_interface` — reads the *given* HTML/CSS text and
  reports the presence of the dynamic-viewport, safe-area footer and
  dialog mechanisms (``height:100dvh``,
  ``padding-bottom:max(6px,env(safe-area-inset-bottom))``,
  ``max-height:90dvh``, ``overscroll-behavior:contain``,
  ``#lab::backdrop``, ``viewport-fit=cover``, ``max-height:22vh``,
  ``@media(max-width:480px)``) plus the presence of the four measured
  control ids ``submit`` (send), ``stop`` (STOP global), ``closeLab``
  (dialog close) and ``status`` in the markup.  Verdict axis is
  mechanisms-present/mechanisms-incomplete — explicitly **not** visibility.
* :func:`assess_viewport_visibility` — the deterministic fixture adapter.
  It consumes a supplied measurement envelope:

      {
        "visual_viewport": {"width": w, "height": h},   # CSS px, required
        "keyboard_inset":  {"bottom": px},              # optional, >= 0
        "safe_area_inset": {"bottom": px},              # optional, >= 0
        "dialog": {"open": bool, "rect": {...}},        # optional (lab)
        "controls": {                                   # partial allowed
          "submit":   {"rect": {"x":..,"y":..,"width":..,"height":..},
                       "occluders": [rect, ...]},       # occluders optional
          "stop": ..., "closeLab": ..., "status": ...
        }
      }

  and classifies each of the four controls VISIBLE / NOT_VISIBLE /
  MISSING_MEASUREMENT / NOT_APPLICABLE_HIDDEN, then an overall verdict
  (``VISIBLE_IN_SUPPLIED_GEOMETRY`` only when every required control is
  fully inside the usable viewport — visual viewport minus
  ``max(keyboard_inset, safe_area_inset)`` — unclipped, of sufficient
  accessible size, inside the open dialog when applicable, and not
  occluded).  An off-screen or clipped send/STOP control, an
  impossible/signed-negative rect, an occluded dialog close control or a
  missing measurement can never qualify as visible.

* The usable bottom inset is ``max(keyboard_inset_bottom,
  safe_area_inset_bottom)``: the shipped footer reserves
  ``max(6px, env(safe-area-inset-bottom))`` and, while the keyboard is
  open, the keyboard inset already subsumes the home-indicator area.
* Minimum accessible size (documented thresholds, fixture-level, not
  device claims): interactive controls need every edge >= 24 CSS px
  (WCAG 2.5.8 target-size floor); the ``status`` live region needs
  height >= 12 CSS px.  Occlusion refuses a control whose centre point
  is covered or whose covered fraction reaches 0.5.
* A rect with a signed-negative width/height is *impossible geometry*:
  the control is NOT_VISIBLE (reason ``IMPOSSIBLE_GEOMETRY``) and the
  run can never report visibility.  Clipping reasons distinguish
  ``OUTSIDE_VIEWPORT`` (no part of the rect falls inside the usable
  viewport — off-screen or fully covered by the bottom inset),
  ``CLIPPED_BELOW_KEYBOARD_OR_SAFE_AREA`` (partially under the bottom
  inset) and ``CLIPPED_BY_VIEWPORT`` (partially cut by a visual-viewport
  edge).  A malformed envelope (unknown keys,
  non-finite or wrongly-signed viewport/insets) raises
  :class:`InvalidFixtureError` — refusal, never a pass.
* Reports carry the actual measured values (rects, visible fraction and
  area, occluded fraction, usable viewport) and are stamped
  ``device_evidence: False`` with a canonical-JSON ``report_sha256`` for
  deterministic comparison.  When the dialog is supplied closed, a
  non-rendered ``closeLab`` is NOT_APPLICABLE_HIDDEN (excluded), but a
  stray non-zero closeLab while the dialog is closed is NOT_VISIBLE.

Window classification mirrors the shipped media query: visual width <=
480 CSS px is ``narrow``, otherwise ``wide``.  All floats in reports are
rounded to 6 decimals for byte-stable canonical digests.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence

SCHEMA = "m05.mobile_viewport_visibility.v27a"
STATIC_SCHEMA = "m05.mobile_interface_static_preflight.v27a"

CONTROL_IDS = ("submit", "stop", "closeLab", "status")
CONTROL_KINDS = {
    "submit": "button",     # #submit "Envoyer ↑"
    "stop": "button",       # #stop "STOP global"
    "closeLab": "button",   # #closeLab "Fermer" inside <dialog id="lab">
    "status": "status",     # #status role=status
}

MIN_BUTTON_EDGE = 24.0
MIN_STATUS_HEIGHT = 12.0
NARROW_MAX_WIDTH = 480.0
OCCLUSION_COVER_FRACTION = 0.5
ROUND_DIGITS = 6
EPS = 1e-9

VISIBLE = "VISIBLE"
NOT_VISIBLE = "NOT_VISIBLE"
MISSING_MEASUREMENT = "MISSING_MEASUREMENT"
NOT_APPLICABLE_HIDDEN = "NOT_APPLICABLE_HIDDEN"

OVERALL_VISIBLE = "VISIBLE_IN_SUPPLIED_GEOMETRY"
OVERALL_NOT_VISIBLE = "NOT_VISIBLE_IN_SUPPLIED_GEOMETRY"
OVERALL_MISSING = "MISSING_MEASUREMENTS"

DEVICE_EVIDENCE = False
EVIDENCE_CLASS = "FIXTURE_GEOMETRY_ONLY_NOT_DEVICE"


class InvalidFixtureError(ValueError):
    """The supplied measurement envelope is malformed; nothing is assessed."""


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _r(value: float) -> float:
    return round(float(value), ROUND_DIGITS)


def _as_number(value, where: str, *, minimum=None, maximum=None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidFixtureError(f"{where}: expected a real number")
    number = float(value)
    if not math.isfinite(number):
        raise InvalidFixtureError(f"{where}: non-finite number")
    if minimum is not None and number < minimum:
        raise InvalidFixtureError(f"{where}: below minimum {minimum}")
    if maximum is not None and number > maximum:
        raise InvalidFixtureError(f"{where}: above maximum {maximum}")
    return number


def _require_mapping(value, where: str) -> Mapping:
    if not isinstance(value, Mapping):
        raise InvalidFixtureError(f"{where}: expected a mapping")
    return value


def _check_keys(data: Mapping, allowed: Sequence[str], where: str) -> None:
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise InvalidFixtureError(f"{where}: unknown keys {unknown}")


def _as_rect(value, where: str) -> tuple[float, float, float, float]:
    data = _require_mapping(value, where)
    _check_keys(data, ("x", "y", "width", "height"), where)
    try:
        x = _as_number(data["x"], f"{where}.x")
        y = _as_number(data["y"], f"{where}.y")
        width = _as_number(data["width"], f"{where}.width")
        height = _as_number(data["height"], f"{where}.height")
    except KeyError as exc:
        raise InvalidFixtureError(f"{where}: missing key {exc.args[0]!r}") from None
    return (x, y, width, height)


def _rect_is_sane(rect) -> bool:
    return rect[2] >= 0.0 and rect[3] >= 0.0


def _intersect(outer, inner):
    ox, oy, ow, oh = outer
    ix, iy, iw, ih = inner
    left = max(ox, ix)
    top = max(oy, iy)
    right = min(ox + ow, ix + iw)
    bottom = min(oy + oh, iy + ih)
    if right - left <= EPS or bottom - top <= EPS:
        return None
    return (left, top, right - left, bottom - top)


def _fully_inside(outer, inner) -> bool:
    ox, oy, ow, oh = outer
    ix, iy, iw, ih = inner
    return (ix >= ox - EPS and iy >= oy - EPS
            and ix + iw <= ox + ow + EPS and iy + ih <= oy + oh + EPS)


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _digest(obj) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------
# static preflight of the actual versioned interface (not device evidence)
# --------------------------------------------------------------------------

STATIC_CSS_MECHANISMS = {
    "app_dynamic_viewport_height": "height:100dvh",
    "app_viewport_fallback": "height:100vh",
    "footer_safe_area_inset": "env(safe-area-inset-bottom)",
    "footer_safe_area_padding": "padding-bottom:max(6px,env(safe-area-inset-bottom))",
    "textarea_keyboard_budget": "max-height:22vh",
    "dialog_max_height_dvh": "max-height:90dvh",
    "dialog_overscroll_contain": "overscroll-behavior:contain",
    "dialog_backdrop": "#lab::backdrop",
    "narrow_breakpoint": "@media(max-width:480px)",
}
REQUIRED_CSS_MECHANISMS = tuple(k for k in STATIC_CSS_MECHANISMS
                                if k != "app_viewport_fallback")

STATIC_HTML_MECHANISMS = {
    "viewport_device_width": "width=device-width",
    "viewport_fit_cover": "viewport-fit=cover",
}
REQUIRED_HTML_MECHANISMS = tuple(STATIC_HTML_MECHANISMS)


def parse_static_interface(html_text: str, css_text: str) -> dict:
    """Record which layout mechanisms the versioned interface ships.

    A static rule is *not* device evidence and this function can never
    emit a visibility verdict; it reports mechanisms present/missing.
    """
    if not isinstance(html_text, str) or not isinstance(css_text, str):
        raise TypeError("html_text and css_text must be strings")
    html_norm = "".join(html_text.split())
    css_norm = "".join(css_text.split())

    css_found = {name: token in css_norm
                 for name, token in STATIC_CSS_MECHANISMS.items()}
    html_found = {name: token in html_norm
                  for name, token in STATIC_HTML_MECHANISMS.items()}
    controls = {cid: f'id="{cid}"' in html_norm for cid in CONTROL_IDS}

    missing = [name for name in REQUIRED_CSS_MECHANISMS if not css_found[name]]
    missing += [name for name in REQUIRED_HTML_MECHANISMS if not html_found[name]]
    missing += [f"control:{cid}" for cid, present in controls.items() if not present]

    return {
        "schema": STATIC_SCHEMA,
        "kind": "STATIC_PREFLIGHT_NOT_VISIBILITY",
        "device_evidence": DEVICE_EVIDENCE,
        "static_rule_is_device_evidence": False,
        "css_mechanisms": css_found,
        "html_mechanisms": html_found,
        "controls_in_html": controls,
        "missing": missing,
        "status": "MECHANISMS_PRESENT" if not missing else "MECHANISMS_INCOMPLETE",
    }


# --------------------------------------------------------------------------
# fixture adapter
# --------------------------------------------------------------------------

def _parse_inset(fixture: Mapping, key: str) -> float:
    raw = fixture.get(key, {"bottom": 0})
    if raw is None:
        return 0.0
    data = _require_mapping(raw, key)
    _check_keys(data, ("bottom",), key)
    return _as_number(data.get("bottom", 0), f"{key}.bottom", minimum=0.0)


def _evaluate_control(cid: str, rect, occluders, usable, viewport,
                      dialog_open, dialog_rect) -> dict:
    kind = CONTROL_KINDS[cid]
    reasons: list[str] = []
    verdict = VISIBLE

    area = rect[2] * rect[3] if _rect_is_sane(rect) else 0.0
    hit = _intersect(usable, rect)

    if not _rect_is_sane(rect):
        reasons.append("IMPOSSIBLE_GEOMETRY")
    elif area <= EPS:
        reasons.append("ZERO_AREA")
    else:
        if not _fully_inside(usable, rect):
            # OUTSIDE_VIEWPORT: nothing of the control falls inside the
            # usable viewport (off the visual viewport entirely, or fully
            # covered by the keyboard/safe-area bottom inset).  Otherwise
            # the control is partially clipped: under the bottom inset or
            # by a visual-viewport edge.
            if hit is None:
                reasons.append("OUTSIDE_VIEWPORT")
            else:
                usable_bottom = usable[1] + usable[3]
                clipped_under_inset = (
                    usable_bottom < viewport[1] + viewport[3] - EPS
                    and rect[1] + rect[3] > usable_bottom + EPS)
                reasons.append("CLIPPED_BELOW_KEYBOARD_OR_SAFE_AREA"
                               if clipped_under_inset
                               else "CLIPPED_BY_VIEWPORT")
        if kind == "button":
            if rect[2] + EPS < MIN_BUTTON_EDGE or rect[3] + EPS < MIN_BUTTON_EDGE:
                reasons.append("TARGET_TOO_SMALL")
        elif rect[3] + EPS < MIN_STATUS_HEIGHT:
            reasons.append("AREA_TOO_SMALL")
        if dialog_open and cid == "closeLab" and dialog_rect is not None:
            if not _fully_inside(dialog_rect, rect):
                reasons.append("OUTSIDE_OPEN_DIALOG")

        cx = rect[0] + rect[2] / 2.0
        cy = rect[1] + rect[3] / 2.0
        covered_area = 0.0
        centre_covered = False
        for occluder in occluders:
            overlap = _intersect(occluder, rect)
            if overlap is not None:
                covered_area += overlap[2] * overlap[3]
            ox, oy, ow, oh = occluder
            if ox - EPS <= cx <= ox + ow + EPS and oy - EPS <= cy <= oy + oh + EPS:
                centre_covered = True
        covered_fraction = min(1.0, covered_area / area) if area > EPS else 1.0
        if centre_covered or covered_fraction >= OCCLUSION_COVER_FRACTION:
            reasons.append("OCCLUDED")

    if reasons:
        verdict = NOT_VISIBLE

    visible_area = hit[2] * hit[3] if hit is not None else 0.0
    return {
        "id": cid,
        "kind": kind,
        "verdict": verdict,
        "reasons": reasons,
        "measured": {
            "x": _r(rect[0]),
            "y": _r(rect[1]),
            "width": _r(rect[2]),
            "height": _r(rect[3]),
            "fully_within_usable_viewport": _fully_inside(usable, rect),
            "visible_fraction": _r(visible_area / area) if area > EPS else 0.0,
            "visible_area": _r(visible_area),
        },
    }


def assess_viewport_visibility(fixture) -> dict:
    """Classify the four controls from a supplied measurement envelope.

    Raises :class:`InvalidFixtureError` for a malformed envelope.  A
    missing measurement returns verdict ``MISSING_MEASUREMENTS`` overall
    — never visibility.
    """
    fixture = _require_mapping(fixture, "fixture")
    _check_keys(fixture, ("visual_viewport", "keyboard_inset",
                          "safe_area_inset", "dialog", "controls"), "fixture")
    for key in ("visual_viewport", "controls"):
        if key not in fixture:
            raise InvalidFixtureError(f"fixture: missing key {key!r}")

    vp_data = _require_mapping(fixture["visual_viewport"], "visual_viewport")
    _check_keys(vp_data, ("width", "height"), "visual_viewport")
    try:
        vw = _as_number(vp_data["width"], "visual_viewport.width", minimum=EPS)
        vh = _as_number(vp_data["height"], "visual_viewport.height", minimum=EPS)
    except KeyError as exc:
        raise InvalidFixtureError(
            f"visual_viewport: missing key {exc.args[0]!r}") from None
    viewport = (0.0, 0.0, vw, vh)

    keyboard = _parse_inset(fixture, "keyboard_inset")
    safe_area = _parse_inset(fixture, "safe_area_inset")
    effective_inset = max(keyboard, safe_area)
    usable = (0.0, 0.0, vw, max(0.0, vh - effective_inset))

    dialog_open: bool | None = None
    dialog_rect = None
    if "dialog" in fixture and fixture["dialog"] is not None:
        dialog = _require_mapping(fixture["dialog"], "dialog")
        _check_keys(dialog, ("open", "rect"), "dialog")
        if not isinstance(dialog.get("open"), bool):
            raise InvalidFixtureError("dialog.open: expected a bool")
        dialog_open = dialog["open"]
        if "rect" in dialog and dialog["rect"] is not None:
            dialog_rect = _as_rect(dialog["rect"], "dialog.rect")
        if dialog_open and dialog_rect is None:
            raise InvalidFixtureError("dialog.rect: required when dialog is open")
        if dialog_rect is not None and not _rect_is_sane(dialog_rect):
            raise InvalidFixtureError("dialog.rect: impossible geometry")

    raw_controls = _require_mapping(fixture["controls"], "controls")
    unknown = sorted(set(raw_controls) - set(CONTROL_IDS))
    if unknown:
        raise InvalidFixtureError(f"controls: unknown ids {unknown}")

    parsed_entries: dict[str, tuple | None] = {}
    for cid in CONTROL_IDS:
        if cid not in raw_controls or raw_controls[cid] is None:
            parsed_entries[cid] = None
            continue
        entry = _require_mapping(raw_controls[cid], f"controls.{cid}")
        _check_keys(entry, ("rect", "occluders"), f"controls.{cid}")
        rect_raw = entry.get("rect")
        if rect_raw is None:
            parsed_entries[cid] = None
            continue
        rect = _as_rect(rect_raw, f"controls.{cid}.rect")
        occluders = []
        if "occluders" in entry and entry["occluders"] is not None:
            raw_occluders = entry["occluders"]
            if isinstance(raw_occluders, (str, bytes)) or not isinstance(
                    raw_occluders, Sequence):
                raise InvalidFixtureError(f"controls.{cid}.occluders: expected a list")
            for i, occluder in enumerate(raw_occluders):
                occluders.append(_as_rect(occluder,
                                          f"controls.{cid}.occluders[{i}]"))
        parsed_entries[cid] = (rect, occluders)

    controls_report: dict[str, dict] = {}
    missing_ids: list[str] = []
    not_applicable_ids: list[str] = []
    not_visible_ids: list[str] = []

    for cid in CONTROL_IDS:
        entry = parsed_entries[cid]
        if dialog_open is False and cid == "closeLab":
            if entry is None:
                not_applicable_ids.append(cid)
                controls_report[cid] = {
                    "id": cid, "kind": CONTROL_KINDS[cid],
                    "verdict": NOT_APPLICABLE_HIDDEN,
                    "reasons": ["DIALOG_CLOSED_NOT_RENDERED"], "measured": None,
                }
                continue
            rect, occluders = entry
            if _rect_is_sane(rect) and rect[2] * rect[3] <= EPS:
                not_applicable_ids.append(cid)
                controls_report[cid] = {
                    "id": cid, "kind": CONTROL_KINDS[cid],
                    "verdict": NOT_APPLICABLE_HIDDEN,
                    "reasons": ["DIALOG_CLOSED_ZERO_AREA"],
                    "measured": {
                        "x": _r(rect[0]), "y": _r(rect[1]),
                        "width": _r(rect[2]), "height": _r(rect[3]),
                        "fully_within_usable_viewport": False,
                        "visible_fraction": 0.0, "visible_area": 0.0,
                    },
                }
                continue
            # A non-zero closeLab rect while the dialog is closed is a
            # stray render: never visible, whatever the other geometry.
            report = _evaluate_control(cid, rect, occluders, usable, viewport,
                                       dialog_open, dialog_rect)
            report["verdict"] = NOT_VISIBLE
            report["reasons"] = ["RENDERED_WITHOUT_OPEN_DIALOG"]
            not_visible_ids.append(cid)
            controls_report[cid] = report
            continue

        if entry is None:
            missing_ids.append(cid)
            controls_report[cid] = {
                "id": cid, "kind": CONTROL_KINDS[cid],
                "verdict": MISSING_MEASUREMENT,
                "reasons": ["MISSING_MEASUREMENT"], "measured": None,
            }
            continue

        rect, occluders = entry
        report = _evaluate_control(cid, rect, occluders, usable, viewport,
                                   bool(dialog_open), dialog_rect)
        if report["verdict"] == NOT_VISIBLE:
            not_visible_ids.append(cid)
        controls_report[cid] = report

    if missing_ids:
        overall = OVERALL_MISSING
    elif not_visible_ids:
        overall = OVERALL_NOT_VISIBLE
    else:
        overall = OVERALL_VISIBLE

    report = {
        "schema": SCHEMA,
        "evidence_class": EVIDENCE_CLASS,
        "device_evidence": DEVICE_EVIDENCE,
        "window": {
            "visual_width": _r(vw),
            "visual_height": _r(vh),
            "class": "narrow" if vw <= NARROW_MAX_WIDTH else "wide",
        },
        "usable_viewport": {
            "x": 0.0, "y": 0.0, "width": _r(usable[2]), "height": _r(usable[3]),
            "keyboard_inset_bottom": _r(keyboard),
            "safe_area_inset_bottom": _r(safe_area),
            "effective_bottom_inset": _r(effective_inset),
        },
        "dialog": None if dialog_open is None else {
            "open": dialog_open,
            "rect": None if dialog_rect is None else {
                "x": _r(dialog_rect[0]), "y": _r(dialog_rect[1]),
                "width": _r(dialog_rect[2]), "height": _r(dialog_rect[3]),
            },
        },
        "controls": controls_report,
        "missing_controls": missing_ids,
        "not_applicable_controls": not_applicable_ids,
        "not_visible_controls": not_visible_ids,
        "verdict": overall,
        "verdict_note": ("fixture geometry classification of supplied "
                         "measurements; not a device or product result"),
    }
    report["report_sha256"] = _digest(report)
    return report


def read_deploy_interface(root) -> tuple[str, str]:
    """Read-only helper returning (html_text, css_text) of the versioned
    conversation surface under ``root`` (repo root)."""
    from pathlib import Path

    base = Path(root) / "deploy" / "conversation"
    html = (base / "index.html").read_text(encoding="utf-8")
    css = (base / "style.css").read_text(encoding="utf-8")
    return html, css
