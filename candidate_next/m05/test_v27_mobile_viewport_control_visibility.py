"""Tests for the V27 M05 mobile viewport control-visibility fixture adapter.

Dimensions (nominal, boundary, adversarial, static, determinism; ZERO
skipped tests).  Everything is supplied synthetic geometry: no browser,
no screenshots, no device, no network, no wall clock, no filesystem
writes (the static tests only read the two versioned interface files).

* N  nominal   -- coherent narrow phone window (390x664, safe-area 34,
                  lab open): send, STOP global, closeLab and status are
                  all VISIBLE with measured values; wide window
                  (1180x820) likewise; narrow keyboard-open reflow with
                  footer lifted above the keyboard inset stays visible.
* N  nominal   -- dialog closed: an unrendered closeLab is
                  NOT_APPLICABLE_HIDDEN and does not block the footer
                  verdict.
* X  negative  -- STOP clipped below the keyboard inset, send fully
                  off-screen right / left, closeLab occluded by a
                  supplied occluder, closeLab outside the open dialog,
                  status missing measurement: none may qualify visible.
* X  negative  -- impossible geometry (signed-negative width/height) and
                  zero-area rects are NOT_VISIBLE; stray non-zero
                  closeLab while the dialog is closed is NOT_VISIBLE.
* X  negative  -- malformed envelopes (unknown keys, non-positive or
                  non-finite viewport, negative insets, dialog open
                  without rect, non-bool open, bad occluder list) raise
                  InvalidFixtureError: refusal, never a pass.
* B  boundary  -- narrow/wide split at exactly 480 CSS px; target-size
                  floor at 24 px edges and 12 px status height;
                  occlusion covered-fraction boundary around 0.5.
* S  static    -- the real versioned deploy/conversation/index.html and
                  style.css ship the dynamic-viewport (100dvh),
                  safe-area footer, 90dvh dialog, backdrop, 22vh
                  textarea, 480px breakpoint and viewport-fit=cover
                  mechanisms with all four control ids; a stripped CSS
                  reports MECHANISMS_INCOMPLETE; the static preflight
                  never emits a visibility verdict (a static rule is
                  not device evidence).
* C  determinism -- identical envelopes give byte-identical canonical
                  reports and digests; moving one control changes the
                  digest.

DEV_CANDIDATE_ONLY: local fixture evidence, not product qualification.
"""
import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_mobile_viewport_control_visibility import (  # noqa: E402
    CONTROL_IDS,
    InvalidFixtureError,
    MIN_BUTTON_EDGE,
    MIN_STATUS_HEIGHT,
    NOT_APPLICABLE_HIDDEN,
    NOT_VISIBLE,
    OVERALL_MISSING,
    OVERALL_NOT_VISIBLE,
    OVERALL_VISIBLE,
    VISIBLE,
    MISSING_MEASUREMENT,
    assess_viewport_visibility,
    canonical_json,
    parse_static_interface,
    read_deploy_interface,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def rect(x, y, width, height):
    return {"x": x, "y": y, "width": width, "height": height}


def narrow_phone_fixture(**overrides):
    """Coherent 390x664 phone window, safe-area 34, lab open."""
    fixture = {
        "visual_viewport": {"width": 390, "height": 664},
        "keyboard_inset": {"bottom": 0},
        "safe_area_inset": {"bottom": 34},
        "dialog": {"open": True, "rect": rect(15, 60, 360, 540)},
        "controls": {
            "status": {"rect": rect(16, 520, 280, 16)},
            "submit": {"rect": rect(296, 548, 78, 40)},
            "stop": {"rect": rect(300, 592, 74, 24)},
            "closeLab": {"rect": rect(345, 68, 26, 33)},
        },
    }
    fixture.update(copy.deepcopy(overrides))
    for key, value in overrides.items():
        if key not in ("visual_viewport", "keyboard_inset", "safe_area_inset",
                       "dialog", "controls") and value is not None:
            fixture[key] = value
    return fixture


def wide_fixture():
    return {
        "visual_viewport": {"width": 1180, "height": 820},
        "keyboard_inset": {"bottom": 0},
        "safe_area_inset": {"bottom": 0},
        "dialog": {"open": True, "rect": rect(310, 140, 560, 600)},
        "controls": {
            "status": {"rect": rect(40, 700, 400, 18)},
            "submit": {"rect": rect(1000, 700, 120, 44)},
            "stop": {"rect": rect(1020, 760, 90, 28)},
            "closeLab": {"rect": rect(820, 152, 30, 34)},
        },
    }


class NominalGeometryTests(unittest.TestCase):
    def test_narrow_phone_all_controls_visible_with_measured_values(self):
        report = assess_viewport_visibility(narrow_phone_fixture())
        self.assertEqual(report["verdict"], OVERALL_VISIBLE)
        self.assertEqual(report["window"]["class"], "narrow")
        self.assertIs(report["device_evidence"], False)
        self.assertEqual(report["missing_controls"], [])
        self.assertEqual(report["not_visible_controls"], [])
        for cid in CONTROL_IDS:
            control = report["controls"][cid]
            self.assertEqual(control["verdict"], VISIBLE, control)
            self.assertEqual(control["reasons"], [])
            self.assertIs(control["measured"]["fully_within_usable_viewport"], True)
            self.assertAlmostEqual(control["measured"]["visible_fraction"], 1.0)
            self.assertGreater(control["measured"]["visible_area"], 0.0)
        usable = report["usable_viewport"]
        self.assertEqual(usable["effective_bottom_inset"], 34.0)
        self.assertEqual(usable["height"], 664.0 - 34.0)

    def test_wide_synthetic_window_all_controls_visible(self):
        report = assess_viewport_visibility(wide_fixture())
        self.assertEqual(report["verdict"], OVERALL_VISIBLE)
        self.assertEqual(report["window"]["class"], "wide")
        for cid in CONTROL_IDS:
            self.assertEqual(report["controls"][cid]["verdict"], VISIBLE)

    def test_keyboard_open_reflow_above_inset_stays_visible(self):
        fixture = narrow_phone_fixture(
            keyboard_inset={"bottom": 336},
            dialog={"open": True, "rect": rect(15, 40, 360, 270)},
            controls={
                "status": {"rect": rect(16, 180, 280, 16)},
                "submit": {"rect": rect(296, 236, 78, 40)},
                "stop": {"rect": rect(300, 280, 74, 24)},
                "closeLab": {"rect": rect(345, 48, 26, 26)},
            },
        )
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_VISIBLE)
        usable = report["usable_viewport"]
        self.assertEqual(usable["effective_bottom_inset"], 336.0)
        self.assertEqual(usable["height"], 664.0 - 336.0)
        for cid in CONTROL_IDS:
            self.assertEqual(report["controls"][cid]["verdict"], VISIBLE)

    def test_dialog_closed_unrendered_closelab_is_not_applicable(self):
        fixture = narrow_phone_fixture(dialog={"open": False})
        del fixture["controls"]["closeLab"]
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_VISIBLE)
        self.assertEqual(report["not_applicable_controls"], ["closeLab"])
        self.assertEqual(report["controls"]["closeLab"]["verdict"],
                         NOT_APPLICABLE_HIDDEN)
        for cid in ("submit", "stop", "status"):
            self.assertEqual(report["controls"][cid]["verdict"], VISIBLE)


class NegativeGeometryTests(unittest.TestCase):
    def test_stop_clipped_below_keyboard_inset_never_visible(self):
        fixture = narrow_phone_fixture(
            keyboard_inset={"bottom": 336},
            dialog={"open": True, "rect": rect(15, 40, 360, 270)},
            controls={
                "status": {"rect": rect(16, 180, 280, 16)},
                "submit": {"rect": rect(296, 236, 78, 40)},
                # partially below the usable bottom (328): 300 + 40 > 328
                "stop": {"rect": rect(300, 300, 74, 40)},
                "closeLab": {"rect": rect(345, 48, 26, 26)},
            },
        )
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_NOT_VISIBLE)
        self.assertEqual(report["not_visible_controls"], ["stop"])
        stop = report["controls"]["stop"]
        self.assertIn("CLIPPED_BELOW_KEYBOARD_OR_SAFE_AREA", stop["reasons"])
        self.assertLess(stop["measured"]["visible_fraction"], 1.0)

    def test_stop_fully_below_keyboard_inset_never_visible(self):
        fixture = narrow_phone_fixture(keyboard_inset={"bottom": 336})
        fixture["controls"]["stop"] = {"rect": rect(300, 592, 74, 24)}
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_NOT_VISIBLE)
        self.assertIn("OUTSIDE_VIEWPORT", report["controls"]["stop"]["reasons"])

    def test_send_offscreen_right_and_left_never_visible(self):
        for x in (390.0, -84.0):
            fixture = narrow_phone_fixture()
            fixture["controls"]["submit"] = {"rect": rect(x, 548, 78, 40)}
            report = assess_viewport_visibility(fixture)
            with self.subTest(x=x):
                self.assertEqual(report["verdict"], OVERALL_NOT_VISIBLE)
                submit = report["controls"]["submit"]
                self.assertEqual(submit["verdict"], NOT_VISIBLE)
                self.assertIn("OUTSIDE_VIEWPORT", submit["reasons"])
                self.assertEqual(submit["measured"]["visible_fraction"], 0.0)

    def test_send_clipped_at_right_edge_never_visible(self):
        fixture = narrow_phone_fixture()
        fixture["controls"]["submit"] = {"rect": rect(350, 548, 78, 40)}
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_NOT_VISIBLE)
        self.assertIn("CLIPPED_BY_VIEWPORT",
                      report["controls"]["submit"]["reasons"])
        self.assertLess(report["controls"]["submit"]["measured"]["visible_fraction"], 1.0)

    def test_occluded_close_lab_never_visible(self):
        fixture = narrow_phone_fixture()
        fixture["controls"]["closeLab"]["occluders"] = [rect(340, 60, 40, 45)]
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_NOT_VISIBLE)
        close_lab = report["controls"]["closeLab"]
        self.assertEqual(close_lab["verdict"], NOT_VISIBLE)
        self.assertIn("OCCLUDED", close_lab["reasons"])

    def test_close_lab_outside_open_dialog_never_visible(self):
        fixture = narrow_phone_fixture(
            dialog={"open": True, "rect": rect(20, 70, 350, 520)})
        fixture["controls"]["closeLab"] = {"rect": rect(25, 58, 22, 33)}
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_NOT_VISIBLE)
        self.assertIn("OUTSIDE_OPEN_DIALOG",
                      report["controls"]["closeLab"]["reasons"])

    def test_missing_status_measurement_never_qualifies(self):
        fixture = narrow_phone_fixture()
        del fixture["controls"]["status"]
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_MISSING)
        self.assertEqual(report["missing_controls"], ["status"])
        self.assertIsNone(report["controls"]["status"]["measured"])
        self.assertNotEqual(report["verdict"], OVERALL_VISIBLE)

    def test_signed_negative_geometry_never_visible(self):
        for bad in (rect(296, 548, -78, 40), rect(296, 548, 78, -40)):
            fixture = narrow_phone_fixture()
            fixture["controls"]["submit"] = {"rect": bad}
            report = assess_viewport_visibility(fixture)
            with self.subTest(rect=bad):
                self.assertEqual(report["verdict"], OVERALL_NOT_VISIBLE)
                self.assertIn("IMPOSSIBLE_GEOMETRY",
                              report["controls"]["submit"]["reasons"])
                self.assertEqual(
                    report["controls"]["submit"]["measured"]["visible_fraction"],
                    0.0)

    def test_zero_area_control_never_visible(self):
        fixture = narrow_phone_fixture()
        fixture["controls"]["stop"] = {"rect": rect(300, 592, 0, 24)}
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_NOT_VISIBLE)
        self.assertIn("ZERO_AREA", report["controls"]["stop"]["reasons"])

    def test_stray_close_lab_with_closed_dialog_never_visible(self):
        fixture = narrow_phone_fixture(dialog={"open": False})
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_NOT_VISIBLE)
        self.assertIn("RENDERED_WITHOUT_OPEN_DIALOG",
                      report["controls"]["closeLab"]["reasons"])
        self.assertEqual(report["controls"]["closeLab"]["verdict"], NOT_VISIBLE)

    def test_small_targets_never_visible(self):
        fixture = narrow_phone_fixture()
        fixture["controls"]["stop"] = {"rect": rect(300, 596, 20, 10)}
        fixture["controls"]["status"] = {
            "rect": rect(16, 520, 280, MIN_STATUS_HEIGHT - 4)}
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_NOT_VISIBLE)
        self.assertIn("TARGET_TOO_SMALL", report["controls"]["stop"]["reasons"])
        self.assertIn("AREA_TOO_SMALL", report["controls"]["status"]["reasons"])


class InvalidEnvelopeTests(unittest.TestCase):
    def assert_refused(self, fixture):
        with self.assertRaises(InvalidFixtureError):
            assess_viewport_visibility(fixture)

    def test_malformed_envelopes_refuse_without_verdict(self):
        base = narrow_phone_fixture()
        cases = {
            "negative_viewport": _with(base, visual_viewport={"width": 390, "height": -664}),
            "zero_viewport": _with(base, visual_viewport={"width": 0, "height": 664}),
            "nan_viewport": _with(base, visual_viewport={"width": float("nan"), "height": 664}),
            "negative_inset": _with(base, keyboard_inset={"bottom": -5}),
            "unknown_top_key": _with(base, extra="nope"),
            "unknown_control": _with(base, controls={**base["controls"], "header": {"rect": rect(0, 0, 10, 10)}}),
            "unknown_control_key": _with(base, controls={**base["controls"], "stop": {"rect": rect(0, 592, 74, 24), "z": 3}}),
            "dialog_open_without_rect": _with(base, dialog={"open": True}),
            "dialog_open_non_bool": _with(base, dialog={"open": "yes", "rect": rect(15, 60, 360, 540)}),
            "dialog_negative_rect": _with(base, dialog={"open": True, "rect": rect(15, 60, -360, 540)}),
            "occluders_not_list": _with(base, controls={**base["controls"], "closeLab": {"rect": rect(345, 68, 22, 33), "occluders": "backdrop"}}),
            "missing_controls_key": {"visual_viewport": {"width": 390, "height": 664}},
        }
        for name, fixture in cases.items():
            with self.subTest(case=name):
                self.assert_refused(fixture)


def _with(fixture, **overrides):
    clone = copy.deepcopy(fixture)
    clone.update(overrides)
    return clone


class BoundaryTests(unittest.TestCase):
    def test_narrow_wide_split_at_media_breakpoint(self):
        narrow = narrow_phone_fixture()
        narrow["visual_viewport"] = {"width": 480, "height": 900}
        wide = narrow_phone_fixture()
        wide["visual_viewport"] = {"width": 480.5, "height": 900}
        self.assertEqual(assess_viewport_visibility(narrow)["window"]["class"],
                         "narrow")
        self.assertEqual(assess_viewport_visibility(wide)["window"]["class"],
                         "wide")

    def test_target_size_floor_exact_edges_still_visible(self):
        fixture = narrow_phone_fixture()
        fixture["controls"]["stop"] = {
            "rect": rect(300, 592, MIN_BUTTON_EDGE, MIN_BUTTON_EDGE)}
        fixture["controls"]["status"] = {
            "rect": rect(16, 520, 280, MIN_STATUS_HEIGHT)}
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_VISIBLE)

    def test_occlusion_cover_fraction_boundary(self):
        # button 100x40 at (200, 500); occluder covers 60% -> refused.
        fixture = narrow_phone_fixture()
        fixture["controls"]["stop"] = {
            "rect": rect(200, 500, 100, 40),
            "occluders": [rect(200, 500, 60, 40)]}
        report = assess_viewport_visibility(fixture)
        self.assertIn("OCCLUDED", report["controls"]["stop"]["reasons"])

        # 40% covered, centre free -> still visible.
        fixture["controls"]["stop"]["occluders"] = [rect(200, 500, 40, 40)]
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["verdict"], OVERALL_VISIBLE)

    def test_full_keyboard_inset_leaves_no_usable_area_for_footer(self):
        fixture = narrow_phone_fixture(keyboard_inset={"bottom": 700})
        report = assess_viewport_visibility(fixture)
        self.assertEqual(report["usable_viewport"]["height"], 0.0)
        self.assertEqual(report["verdict"], OVERALL_NOT_VISIBLE)
        for cid in ("submit", "stop", "status"):
            self.assertEqual(report["controls"][cid]["verdict"], NOT_VISIBLE)


class StaticInterfaceTests(unittest.TestCase):
    def test_versioned_interface_ships_required_mechanisms(self):
        html, css = read_deploy_interface(REPO_ROOT)
        report = parse_static_interface(html, css)
        self.assertEqual(report["status"], "MECHANISMS_PRESENT",
                         report["missing"])
        for key in ("app_dynamic_viewport_height", "footer_safe_area_padding",
                    "dialog_max_height_dvh", "dialog_overscroll_contain",
                    "dialog_backdrop", "textarea_keyboard_budget",
                    "narrow_breakpoint", "viewport_fit_cover"):
            self.assertTrue(report["css_mechanisms"].get(key,
                              key in report["html_mechanisms"] and
                              report["html_mechanisms"][key]), key)
        for cid in CONTROL_IDS:
            self.assertTrue(report["controls_in_html"][cid], cid)

    def test_static_preflight_is_never_a_visibility_verdict(self):
        html, css = read_deploy_interface(REPO_ROOT)
        report = parse_static_interface(html, css)
        self.assertIs(report["device_evidence"], False)
        self.assertIs(report["static_rule_is_device_evidence"], False)
        self.assertEqual(report["kind"], "STATIC_PREFLIGHT_NOT_VISIBILITY")
        self.assertNotIn("verdict", report)
        self.assertNotIn("controls", report)
        self.assertNotIn(OVERALL_VISIBLE, canonical_json(report))

    def test_stripped_css_reports_incomplete_mechanisms(self):
        html, css = read_deploy_interface(REPO_ROOT)
        stripped = css.replace("height:100dvh", "height:100vh")
        stripped = stripped.replace(
            "padding-bottom:max(6px,env(safe-area-inset-bottom))",
            "padding-bottom:6px")
        report = parse_static_interface(html, stripped)
        self.assertEqual(report["status"], "MECHANISMS_INCOMPLETE")
        self.assertIn("app_dynamic_viewport_height", report["missing"])
        self.assertIn("footer_safe_area_inset", report["missing"])
        self.assertIn("footer_safe_area_padding", report["missing"])

    def test_static_preflight_type_errors(self):
        with self.assertRaises(TypeError):
            parse_static_interface(None, "x")
        with self.assertRaises(TypeError):
            parse_static_interface("x", 7)


class DeterminismTests(unittest.TestCase):
    def test_identical_envelopes_produce_identical_reports(self):
        first = assess_viewport_visibility(narrow_phone_fixture())
        second = assess_viewport_visibility(narrow_phone_fixture())
        self.assertEqual(canonical_json(first), canonical_json(second))
        self.assertEqual(first["report_sha256"], second["report_sha256"])

    def test_digest_changes_when_geometry_changes(self):
        base = narrow_phone_fixture()
        moved = narrow_phone_fixture()
        moved["controls"]["stop"]["rect"]["y"] = 580
        first = assess_viewport_visibility(base)
        second = assess_viewport_visibility(moved)
        self.assertNotEqual(first["report_sha256"], second["report_sha256"])

    def test_report_floats_are_rounded_and_serializable(self):
        fixture = narrow_phone_fixture()
        fixture["visual_viewport"]["width"] = 390.123456789
        fixture["controls"]["stop"]["rect"]["height"] = 24.0000001
        report = assess_viewport_visibility(fixture)
        text = canonical_json(report)  # allow_nan=False, strict JSON
        self.assertIn('"visual_width":390.123457', text)
        self.assertNotIn("NaN", text)


if __name__ == "__main__":
    unittest.main()
