"""AGX Racing V4.9 comprehensive attack candidate, derived from V4.8.

This is a *model-based controller*, not a trained reinforcement-learning model.
It uses only public observations and no track-specific coordinates. This
experiment retains V4.7's guarded solo-pace lift and V4.5's collision,
traction, pit, and setup safeguards. V4.8 increases passing-lane initiative
and introduces a bounded additional attack on safe, broad straights (including
wet races). Historical action replay cannot prove closed-loop lap safety.

Version: v49-20261125 (experimental, no platform result)
"""

import math


# Frozen V4 baseline gains; do not alter them when comparing the pilot.
PARAMS = {
    "heading_gain": 2.1,
    "yaw_gain": 0.55,
    "lane_gain": 0.95,
    "dry_lat_accel": 10.2,
    "dry_brake_accel": 6.4,
    "steer_step": 0.19,
}

# Small estimated pace lifts, declining with wetness. These are hypotheses
# for a platform A/B test, NOT claims about physical tyre grip.
PACE_PILOT = {
    "dry_lateral_gain": 0.14,
    "wet_lateral_gain": 0.10,
    "dry_braking_gain": 0.12,
    "wet_braking_gain": 0.08,
    "dry_speed_gain_mps": 2.0,
    "wet_speed_gain_mps": 1.5,
    "max_extra_throttle": 0.18,
    "max_brake_release": 0.08,
    "brake_deadband": 0.025,
}

# Qualification on Crossover remained P9/P10 even without traffic or stops;
# V4.4 never boosts mid-corner speed where preview curvature exceeds .027.
# Probe a *small* extra lateral envelope in stable, wide, mostly-dry corners.
# Wet running, large offsets, fast yaw, sliding, and near-wall states fall
# back exactly to V4.4. No track identity or absolute s coordinate is used.
CORNER_PILOT = {
    "max_extra_lateral_gain": 0.16,
    "max_extra_braking_gain": 0.04,
    "max_extra_target_mps": 1.25,
    "max_wetness": 0.65,
    "full_gain_wetness": 0.25,
    "min_curvature": 0.012,
    "max_curvature": 0.050,
    "heading_limit": 0.055,
    "yaw_limit": 0.12,
    "lane_limit_m": 2.0,
    "minimum_side_clearance_m": 3.4,
}

# Long-range lateral-offset following: keep the V4.4 collision rule within
# 18 m or with a same-lane rival; relax by at most 1.5 m/s only when both
# geometry and public telemetry indicate an unusually wide passing margin.
TRAFFIC_PILOT = {
    "min_gap_m": 18.0,
    "min_lateral_separation_m": 2.05,
    "max_extra_target_mps": 2.0,
    "max_wetness": 0.65,
}

# V4.5's dry Crossover qualifier had no nearby rivals, but still qualified
# P10/10; another wet Highland qualifier was already P2/10. V4.6 only changes
# race steering. Test a SMALL additional braking-envelope allowance in stable
# mostly-dry bend approaches, rather than loosening all wet/edge speed caps.
# No changes are permitted while sliding, near a wall, or in the pits.
SOLO_PACE = {
    "enabled": True,
    "max_wetness": 0.70,
    "full_gain_wetness": 0.20,
    "minimum_speed_mps": 12.0,
    "max_abs_n_m": 1.65,
    "max_abs_heading_error": 0.055,
    "max_abs_yaw_rate": 0.12,
    "minimum_clearance_m": 3.6,
    "min_near_curvature": 0.0035,
    "max_near_curvature": 0.055,
    "max_preview_curvature": 0.065,
    "straight_approach_near_limit": 0.0035,
    "straight_approach_preview_limit": 0.006,
    "straight_approach_future_bend": 0.009,
    "straight_approach_gain": 0.60,
    "max_target_lift_mps": 1.8,
    "max_extra_throttle_vs_v46": 0.10,
    "max_brake_release_vs_v46": 0.035,
}

# Additional V4.8 experimental controller. A longer view of the road is
# required because the V4.7 single-car pilot mostly ignores wet races and
# its global speed cap can be unnecessarily limiting on uninterrupted straights.
# It *never* unlocks the old rival cap for an overlapping lane, and it does
# not increase throttle/brake release in sliding, off-centre or near-wall states.
STRAIGHT_ATTACK = {
    "enabled": True,
    "min_preview_rows": 12,
    "minimum_speed_mps": 18.0,
    "near_curvature_limit": 0.0035,  # 0-90 m
    "far_curvature_limit": 0.0045,   # 0-180 m
    "maximum_abs_n_m": 1.8,
    "maximum_abs_heading": 0.045,
    "maximum_abs_yaw": 0.12,
    "minimum_side_clearance_m": 3.7,
    "minimum_rival_gap_m": 35.0,
    "dry_max_speed_lift_mps": 7.0,
    "wet_max_speed_lift_mps": 3.5,
    "dry_max_extra_throttle": 0.32,
    "wet_max_extra_throttle": 0.22,
    "dry_max_brake_release": 0.11,
    "wet_max_brake_release": 0.065,
}

# Passing acceleration is attempted only when an ongoing pass has already
# produced genuine lateral clearance and there is a meaningful front gap.
# Very close rivals (< 15 m) or lateral spacing below 2.2 m retain V4.6's cap.
WET_PASS_ATTACK = {
    "enabled": True,
    "min_wetness": 0.65,
    "min_gap_m": 15.0,
    "max_gap_m": 43.0,
    "min_lateral_separation_m": 2.2,
    "min_planned_offset_m": 1.45,
    "min_wall_clearance_m": 3.1,
    "max_abs_heading": 0.055,
    "max_abs_yaw_rate": 0.12,
    "max_preview_curvature": 0.010,
    "max_speed_lift_mps": 2.2,
}

# The historical V4.4 replay is the contract for this experiment: a new
# target-speed threshold must never cause an unbounded action jump.
V45_LIMITS = {
    "max_extra_throttle_vs_v44": 0.12,
    "max_brake_release_vs_v44": 0.055,
}

# The V4.5 Highland wet race spent ~62% of decisions under a rival cap,
# mostly with a car within 15 m and <1.5 m lateral separation. Loosening
# throttle in that state would increase collision risk, so V4.6 instead tests
# a *small, gradual passing lane offset* only on very wide straight sections.
# It continues to obey the original close-rival longitudinal cap until the
# simulator reports the cars are sufficiently separated laterally.
PASSING = {
    "min_preview_rows": 6,
    "max_start_curvature": 0.010,
    "max_continue_curvature": 0.016,
    "minimum_half_width_m": 6.0,
    "minimum_wall_clearance_m": 3.0,
    "desired_lateral_offset_m": 3.10,
    "min_start_gap_m": 7.0,
    "max_start_gap_m": 50.0,
    "finish_gap_m": -12.0,
    "minimum_speed_advantage_mps": 1.2,
    "start_max_relative_lateral_m": 1.3,
    "maximum_abs_steer_change_dry": 0.075,
    "maximum_abs_steer_change_wet": 0.055,
    "offset_step_m_dry": 0.100,
    "offset_step_m_wet": 0.070,
    "maximum_pass_steps": 450,
    "cooldown_steps": 120,
}

# V4.3's Highland match showed rear sliding in about 18.5-21.0% of race
# decisions, usually in short bursts. Keep its conservative torque caps;
# progressive recovery prevents a full-torque rebound after each brief clear
# interval. Higher wetness still gives a smaller allowed throttle.
TRACTION = {
    "dry_slide_throttle_cap": 0.88,
    "wet_slide_throttle_cap": 0.65,
    "max_yaw_cap_reduction": 0.08,
    "yaw_reduction_onset": 0.13,
    "yaw_reduction_span": 0.25,
}


V49_CORNER = {
    "max_wetness": 0.80, "max_abs_n_m": 2.55,
    "max_abs_heading": 0.10, "max_abs_yaw": 0.22,
    "minimum_clearance_m": 3.15,
    "max_target_lift_dry_mps": 3.2, "max_target_lift_wet_mps": 1.2,
    "max_extra_throttle": 0.20, "max_brake_release": 0.10,
}
V49_PIT = {"early_wear_threshold": 0.075, "hot_temp_threshold_c": 112.0}
V49_ERS = {"straight_curvature": 0.0065, "mild_curvature": 0.014,
           "minimum_clearance_m": 3.3, "high_mode_soc_mj": 1.5,
           "medium_mode_soc_mj": 2.4}

WHEELBASE_M = 3.4
STEER_MAX_RAD = 0.3

# A race which has been wet is exempt from the dry two-compound requirement.
# Keep this across observations because the track may dry before the finish.
_race_wet_seen = False

# Stateful traction recovery: attack immediately on a slide, release smoothly
# over roughly 0.3-0.4 s to avoid a full-torque / ERS-3 rebound on the next tick.
_traction_throttle_cap = 1.0
_traction_clean_steps = 6
_traction_phase = None

# Short-lived, per-race passing intent. Reset by init() and phase switches;
# never remember an opponent or path across platform matches.
_passing_phase = None
_passing_seat = None
_passing_goal_n = 0.0
_passing_progress_n = 0.0
_passing_steps = 0
_passing_cooldown = 0


def _clip(value, low, high):
    return max(low, min(high, value))


def _float(value, default=0.0):
    try:
        value = float(value)
        return value if math.isfinite(value) else float(default)
    except (TypeError, ValueError, OverflowError):
        return float(default)


def _weather(observation):
    w = observation.get("weather") or {}
    wet = _clip(_float(w.get("track_wetness"))
                + _float(w.get("rain_intensity")) / 60, 0, 1)
    return wet


def _road_preview(observation):
    preview = observation.get("preview") or {}
    raw = preview.get("rows") or []
    rows = []
    for point in raw[:24]:
        if not isinstance(point, (list, tuple)) or len(point) < 5:
            continue
        distance = _float(point[0], -1)
        k = _float(point[1])
        left = _float(point[3], 5.2)
        right = _float(point[4], 5.2)
        if 0 < distance <= 600 and left > 0 and right > 0:
            rows.append((distance, _clip(k, -.15, .15), left, right))
    return rows


def _desired_speed(observation, rows, wet, n, speed, enable_pilot=True,
                   enable_v45=True):
    car = observation.get("self") or {}
    required = ("heading_error", "yaw_rate", "front_sliding",
                "rear_sliding", "pit_state")
    safe_signals = all(key in car for key in required)

    # Keep V4.3's conservative base wetness model. The measured grip lift is
    # applied below only when lane, heading, yaw, walls and preview are safe.
    lateral = PARAMS["dry_lat_accel"] * (1 - .48 * wet)
    braking = PARAMS["dry_brake_accel"] * (1 - .42 * wet)
    maximum = 68 - 16 * wet

    # Boost only if there is runway, grip and steering margin.
    phase = observation.get("phase")
    safe_phase = phase in ("race", "qualifying")
    safe_status = car.get("status") == "racing"
    safe_pit = int(_float(car.get("pit_state"), 1.)) == 0
    sliding = bool(car.get("front_sliding") or car.get("rear_sliding"))
    factor = 0.
    if (enable_pilot and safe_phase and safe_status and safe_pit and safe_signals
            and not sliding and len(rows) >= 2):
        heading = abs(_float(car["heading_error"]))
        yaw = abs(_float(car["yaw_rate"]))
        # Use both road boundaries, not a fixed distance from centerline.
        road_margin = min(min(row[2], row[3]) for row in rows[:3]) - 1.3 - abs(n)
        lane_factor = _clip((3.2 - abs(n)) / 2.2, 0., 1.)
        wall_factor = _clip((road_margin - 1.3) / 2.2, 0., 1.)
        heading_factor = _clip((0.16 - heading) / 0.12, 0., 1.)
        yaw_factor = _clip((0.28 - yaw) / 0.18, 0., 1.)
        # Leave tight, rapidly turning sectors at frozen V4 speed.
        curvature = max(abs(row[1]) for row in rows[:3])
        corner_factor = _clip((0.027 - curvature) / 0.016, 0., 1.)
        factor = (lane_factor * wall_factor * heading_factor * yaw_factor
                  * corner_factor)
    lateral_gain = (PACE_PILOT["dry_lateral_gain"] * (1. - wet)
                    + PACE_PILOT["wet_lateral_gain"] * wet)
    braking_gain = (PACE_PILOT["dry_braking_gain"] * (1. - wet)
                    + PACE_PILOT["wet_braking_gain"] * wet)
    maximum_gain = (PACE_PILOT["dry_speed_gain_mps"] * (1. - wet)
                    + PACE_PILOT["wet_speed_gain_mps"] * wet)
    lateral *= 1 + lateral_gain * factor
    braking *= 1 + braking_gain * factor
    maximum += maximum_gain * factor

    # Explore a slightly higher corner envelope only for well-centered,
    # low-yaw, no-slide, mostly-dry observations with generous wall margin.
    # Preserve the existing V4.4 envelope for comparison and cap the lift.
    original_lateral = lateral
    original_braking = braking
    extra_corner_factor = 0.0
    if (enable_pilot and enable_v45 and safe_phase and safe_status and safe_pit
            and safe_signals and not sliding and len(rows) >= 3
            and speed >= 12.0 and wet < CORNER_PILOT["max_wetness"]):
        heading = abs(_float(car["heading_error"]))
        yaw = abs(_float(car["yaw_rate"]))
        curvature = max(abs(row[1]) for row in rows[:3])
        clearance = min(min(row[2], row[3]) for row in rows[:3]) - abs(n)
        if (abs(n) <= CORNER_PILOT["lane_limit_m"]
                and heading <= CORNER_PILOT["heading_limit"]
                and yaw <= CORNER_PILOT["yaw_limit"]
                and clearance >= CORNER_PILOT["minimum_side_clearance_m"]
                and CORNER_PILOT["min_curvature"] <= curvature
                <= CORNER_PILOT["max_curvature"]):
            dryness = _clip((CORNER_PILOT["max_wetness"] - wet)
                            / (CORNER_PILOT["max_wetness"]
                               - CORNER_PILOT["full_gain_wetness"]), 0., 1.)
            corner_weight = _clip((.055 - curvature) / .04, 0., 1.)
            extra_corner_factor = dryness * corner_weight
            lateral *= (1.0 + CORNER_PILOT["max_extra_lateral_gain"]
                        * extra_corner_factor)
            braking *= (1.0 + CORNER_PILOT["max_extra_braking_gain"]
                        * extra_corner_factor)

    desired = maximum
    original_desired = maximum

    # Backward braking envelope from each preview bend: a car must slow down
    # *before* entering a corner, not after reaching its maximum curvature.
    for distance, curvature, _, _ in rows:
        corner_speed = math.sqrt(lateral / max(abs(curvature), 1e-4))
        available = max(0.0, distance - 7.0)
        cap = math.sqrt(corner_speed * corner_speed + 2 * braking * available)
        desired = min(desired, cap)
        if extra_corner_factor > 0.:
            original_speed = math.sqrt(
                original_lateral / max(abs(curvature), 1e-4))
            original_cap = math.sqrt(
                original_speed * original_speed
                + 2 * original_braking * available)
            original_desired = min(original_desired, original_cap)

    if rows:
        left = min(row[2] for row in rows[:3])
        right = min(row[3] for row in rows[:3])
        safe = (left if n >= 0 else right) - 1.3
        if safe > 0 and abs(n) > safe - .5:
            # Reduce speed when nearly touching a wall, but keep enough
            # forward motion to recover controllability.
            desired = min(desired, max(8., speed * .76))
    if extra_corner_factor > 0.:
        desired = min(desired,
                      original_desired + CORNER_PILOT["max_extra_target_mps"])
    return _clip(desired, 7., maximum)


def _solo_pace_lift(observation, rows, wet, speed, n, heading):
    """Bounded extra speed only where public observations indicate margin.

    This is a *candidate* performance hypothesis, not a tyre-grip estimate:
    old recorded telemetry cannot reveal the new physical outcome.
    """
    car = observation.get("self") or {}
    if (not SOLO_PACE["enabled"]
            or observation.get("phase") not in ("qualifying", "race")
            or car.get("status") != "racing"
            or int(_float(car.get("pit_state"), 1)) != 0
            or wet >= SOLO_PACE["max_wetness"]
            or speed < SOLO_PACE["minimum_speed_mps"]
            or len(rows) < 6
            or abs(n) >= SOLO_PACE["max_abs_n_m"]
            or abs(heading) >= SOLO_PACE["max_abs_heading_error"]
            or abs(_float(car.get("yaw_rate")))
            >= SOLO_PACE["max_abs_yaw_rate"]
            or "front_sliding" not in car or "rear_sliding" not in car
            or car["front_sliding"] or car["rear_sliding"]):
        return 0.0

    clearance = min(min(row[2], row[3]) for row in rows[:6]) - abs(n)
    if clearance <= SOLO_PACE["minimum_clearance_m"]:
        return 0.0
    near_curve = max(abs(row[1]) for row in rows[:3])
    lookahead_curve = max(abs(row[1]) for row in rows[:6])
    far_curve = max((abs(row[1]) for row in rows[6:]), default=0.)
    if (SOLO_PACE["min_near_curvature"] < near_curve
            < SOLO_PACE["max_near_curvature"]
            and lookahead_curve < SOLO_PACE["max_preview_curvature"]):
        # Already turning: extra corner-speed headroom declines toward
        # sharper curves, and vanishes before the strongest preview bend.
        bend = min(_clip((near_curve - .0035) / .009, 0., 1.),
                   _clip((.055 - near_curve) / .020, 0., 1.))
        approach = _clip((.065 - lookahead_curve) / .025, 0., 1.)
    elif (len(rows) >= 10
          and near_curve <= SOLO_PACE["straight_approach_near_limit"]
          and lookahead_curve < SOLO_PACE["straight_approach_preview_limit"]
          and far_curve >= SOLO_PACE["straight_approach_future_bend"]):
        # A bend still >= ~105 m away can cause V4.5 to coast/brake early.
        # Only release a fraction of that command on a stable near-straight
        # approach; resume V4.6 at the next 90-m preview when curvature rises.
        bend = SOLO_PACE["straight_approach_gain"]
        approach = _clip((.006 - lookahead_curve) / .005, 0., 1.)
    else:
        return 0.0

    dryness = _clip((SOLO_PACE["max_wetness"] - wet)
                    / (SOLO_PACE["max_wetness"]
                       - SOLO_PACE["full_gain_wetness"]), 0., 1.)
    lane = _clip((SOLO_PACE["max_abs_n_m"] - abs(n)) / 1.3, 0., 1.)
    heading_margin = _clip(
        (SOLO_PACE["max_abs_heading_error"] - abs(heading)) / .035,
        0., 1.)
    yaw_margin = _clip(
        (SOLO_PACE["max_abs_yaw_rate"]
         - abs(_float(car.get("yaw_rate")))) / .085, 0., 1.)
    wall_margin = _clip(
        (clearance - SOLO_PACE["minimum_clearance_m"]) / 1.5,
        0., 1.)
    return SOLO_PACE["max_target_lift_mps"] * (
        dryness * lane * heading_margin * yaw_margin
        * wall_margin * bend * approach)


def _straight_attack_lift(observation, rows, wet, speed, n, heading):
    """Extra straight-line target, never a general increase of corner grip."""
    cfg = STRAIGHT_ATTACK
    car = observation.get("self") or {}
    if (not cfg["enabled"]
            or observation.get("phase") not in ("race", "qualifying")
            or car.get("status") != "racing"
            or int(_float(car.get("pit_state"), 1.)) != 0
            or len(rows) < cfg["min_preview_rows"]
            or speed < cfg["minimum_speed_mps"]
            or abs(n) >= cfg["maximum_abs_n_m"]
            or abs(heading) >= cfg["maximum_abs_heading"]
            or "front_sliding" not in car or "rear_sliding" not in car
            or "yaw_rate" not in car or car["front_sliding"]
            or car["rear_sliding"]
            or abs(_float(car["yaw_rate"])) >= cfg["maximum_abs_yaw"]):
        return 0.0

    # The visible road should stay nearly straight for at least 180 metres.
    # A close rival in a potentially overlapping lane takes precedence.
    nearby_curve = max(abs(row[1]) for row in rows[:6])
    distant_curve = max(abs(row[1]) for row in rows[:12])
    if (nearby_curve >= cfg["near_curvature_limit"]
            or distant_curve >= cfg["far_curvature_limit"]):
        return 0.0
    clearance = min(min(row[2], row[3]) for row in rows[:6]) - abs(n)
    if clearance <= cfg["minimum_side_clearance_m"]:
        return 0.0
    for rival in observation.get("rivals") or []:
        if not isinstance(rival, dict) or rival.get("status") != "racing":
            continue
        if (0. < _float(rival.get("gap_m"), -100.)
                < cfg["minimum_rival_gap_m"]
                and ("dn" not in rival
                     or abs(_float(rival["dn"])) < 2.8)):
            return 0.0

    near_factor = _clip(
        (cfg["near_curvature_limit"] - nearby_curve) / 0.0027, 0., 1.)
    far_factor = _clip(
        (cfg["far_curvature_limit"] - distant_curve) / 0.0037, 0., 1.)
    lane_factor = _clip(
        (cfg["maximum_abs_n_m"] - abs(n)) / 1.4, 0., 1.)
    heading_factor = _clip(
        (cfg["maximum_abs_heading"] - abs(heading)) / 0.032, 0., 1.)
    yaw_factor = _clip(
        (cfg["maximum_abs_yaw"]
         - abs(_float(car["yaw_rate"]))) / 0.085, 0., 1.)
    wall_factor = _clip(
        (clearance - cfg["minimum_side_clearance_m"]) / 1.5, 0., 1.)
    gain = (cfg["dry_max_speed_lift_mps"] * (1. - wet)
            + cfg["wet_max_speed_lift_mps"] * wet)
    return gain * min(near_factor, far_factor) * (
        lane_factor * heading_factor * yaw_factor * wall_factor)


def _wet_passing_lift(observation, rows, wet, speed, n, heading):
    """Only ease a *distant* rival cap once a pass is physically under way."""
    cfg = WET_PASS_ATTACK
    car = observation.get("self") or {}
    if (not cfg["enabled"] or observation.get("phase") != "race"
            or wet < cfg["min_wetness"]
            or car.get("status") != "racing"
            or int(_float(car.get("pit_state"), 1.)) != 0
            or _passing_seat is None
            or abs(_passing_progress_n) < cfg["min_planned_offset_m"]
            or len(rows) < 6 or speed < 18.
            or abs(heading) >= cfg["max_abs_heading"]
            or "yaw_rate" not in car or "front_sliding" not in car
            or "rear_sliding" not in car or car["front_sliding"]
            or car["rear_sliding"]
            or abs(_float(car["yaw_rate"])) >= cfg["max_abs_yaw_rate"]):
        return 0.0
    if (_passing_goal_n * n <= 0. or abs(n) < 0.9
            or max(abs(row[1]) for row in rows[:6])
            >= cfg["max_preview_curvature"]
            or min(min(row[2], row[3]) for row in rows[:6]) - abs(n)
            < cfg["min_wall_clearance_m"]):
        return 0.0

    rivals = observation.get("rivals") or []
    lead = next((r for r in rivals if isinstance(r, dict)
                 and r.get("status") == "racing"
                 and r.get("seat") == _passing_seat), None)
    if not lead or "dn" not in lead:
        return 0.0
    gap = _float(lead.get("gap_m"), -100.)
    lateral = abs(_float(lead["dn"]))
    if not (cfg["min_gap_m"] < gap < cfg["max_gap_m"]
            and cfg["min_lateral_separation_m"] <= lateral < 2.5):
        return 0.0

    # A second car too close to our proposed line cancels the speed lift.
    for other in rivals:
        if (not isinstance(other, dict)
                or other.get("status") != "racing"
                or other.get("seat") == _passing_seat):
            continue
        if (-10. < _float(other.get("gap_m"), -100.) < 28.
                and ("dn" not in other
                     or abs(_float(other["dn"])) < 2.7)):
            return 0.0
    separation = _clip((lateral - cfg["min_lateral_separation_m"])
                       / 0.3, 0., 1.)
    distance = _clip((gap - cfg["min_gap_m"]) / 4., 0., 1.)
    return cfg["max_speed_lift_mps"] * separation * distance



def _v49_corner_lift(observation, rows, wet, speed, n, heading):
    """Raise medium-bend target only when stable, with clear road ahead."""
    car = observation.get("self") or {}
    if (observation.get("phase") not in ("race", "qualifying")
            or car.get("status") != "racing"
            or int(_float(car.get("pit_state"), 1)) != 0
            or "front_sliding" not in car or "rear_sliding" not in car
            or "yaw_rate" not in car or car["front_sliding"]
            or car["rear_sliding"] or wet >= V49_CORNER["max_wetness"]
            or speed < 16. or len(rows) < 6
            or abs(n) >= V49_CORNER["max_abs_n_m"]
            or abs(heading) >= V49_CORNER["max_abs_heading"]
            or abs(_float(car["yaw_rate"])) >= V49_CORNER["max_abs_yaw"]):
        return 0.
    for rival in (observation.get("rivals") or []):
        if isinstance(rival, dict) and rival.get("status") == "racing":
            if (0. < _float(rival.get("gap_m"), -100.) < 40.
                    and ("dn" not in rival or abs(_float(rival["dn"])) < 2.8)):
                return 0.
    near = max(abs(row[1]) for row in rows[:3])
    future = max(abs(row[1]) for row in rows[:6])
    clearance = min(min(row[2], row[3]) for row in rows[:6]) - abs(n)
    if not (0.003 < near < 0.065 and future < 0.080
            and clearance > V49_CORNER["minimum_clearance_m"]):
        return 0.
    dryness = _clip((V49_CORNER["max_wetness"] - wet) / .58, 0., 1.)
    bend = min(_clip((near - .003) / .010, 0., 1.),
               _clip((.070 - near) / .030, 0., 1.))
    lane = _clip((V49_CORNER["max_abs_n_m"] - abs(n)) / 1.9, 0., 1.)
    head = _clip((V49_CORNER["max_abs_heading"] - abs(heading)) / .070, 0., 1.)
    yaw = _clip((V49_CORNER["max_abs_yaw"] -
                 abs(_float(car["yaw_rate"]))) / .17, 0., 1.)
    wall = _clip((clearance - V49_CORNER["minimum_clearance_m"]) / 1.5, 0., 1.)
    maximum = (V49_CORNER["max_target_lift_dry_mps"] * (1. - wet)
               + V49_CORNER["max_target_lift_wet_mps"] * wet)
    return maximum * dryness * bend * lane * head * yaw * wall


def _v49_ers_mode(observation, rows, speed, n, heading, throttle, brake, base):
    """Deploy ERS earlier only on stable acceleration with road margin."""
    car = observation.get("self") or {}
    if (car.get("status") != "racing"
            or int(_float(car.get("pit_state"), 1)) != 0
            or car.get("front_sliding") or car.get("rear_sliding")
            or abs(heading) >= .075 or abs(n) >= 2.0
            or abs(_float(car.get("yaw_rate"))) >= .16
            or speed <= 18. or throttle < .38 or brake > .01
            or len(rows) < 6):
        return base
    clearance = min(min(row[2], row[3]) for row in rows[:6]) - abs(n)
    if clearance < V49_ERS["minimum_clearance_m"]:
        return base
    for rival in (observation.get("rivals") or []):
        if (isinstance(rival, dict) and rival.get("status") == "racing"
                and 0. < _float(rival.get("gap_m"), -100.) < 30.
                and ("dn" not in rival or abs(_float(rival["dn"])) < 2.6)):
            return base
    curve = max(abs(row[1]) for row in rows[:6])
    soc = _float(car.get("ers_soc_mj"))
    if soc > V49_ERS["high_mode_soc_mj"] and curve < V49_ERS["straight_curvature"]:
        return max(base, 3)
    if soc > V49_ERS["medium_mode_soc_mj"] and curve < V49_ERS["mild_curvature"]:
        return max(base, 2)
    return base


def _command_for_target(target, speed):
    """The frozen speed-to-longitudinal mapping for a lifted target."""
    if speed < 3. and target > 8.:
        return 0.76, 0.
    error = target - speed
    if error > 1.7:
        return _clip(.72 + .045 * error, .72, 1.), 0.
    if error > .3:
        return _clip(.25 + .20 * error, .2, .7), 0.
    if error < -.4:
        return 0., _clip(.095 * (-error), 0., .9)
    return .08, 0.


def _steering(observation, rows, wet, speed, n, heading, yaw_rate):
    if rows:
        k0 = rows[0][1]
        k1 = rows[1][1] if len(rows) > 1 else k0
        curvature = .85 * k0 + .15 * k1
    else:
        curvature = 0.0

    # n_dot ~= speed*sin(heading_error). A positive offset needs a
    # negative heading target so the car moves toward the centre.
    v = max(8., speed)
    target_heading = -math.atan2(PARAMS["lane_gain"] * n, v)
    target_heading = _clip(target_heading, -.28, .28)
    heading_error = heading - target_heading

    # Heading_error_dot ~= yaw_rate - speed * road_curvature.
    # This feedback cancels both lane displacement and yaw drift.
    curvature_cmd = (
        curvature
        - PARAMS["heading_gain"] * heading_error / v
        - PARAMS["yaw_gain"] * (yaw_rate - speed * curvature) / v
    )
    steer = WHEELBASE_M * curvature_cmd / STEER_MAX_RAD

    car = observation.get("self") or {}
    actual_steer = _float(car.get("steer")) / STEER_MAX_RAD
    # Limit the control request relative to actual rack angle; wet starts
    # need a slightly slower ramp to avoid immediate saturation.
    ramp = PARAMS["steer_step"] * (1 - .2 * wet)
    steer = _clip(steer, actual_steer - ramp, actual_steer + ramp)
    return _clip(steer, -.88, .88)


def _passing_lane_offset(observation, rows, wet, speed, n, heading, yaw_rate):
    """Return a gradual lateral passing target, or zero to keep V4.5 lane.

    Existing collision-speed limits are not overridden. The offset is based
    only on current public rival positions and road preview; it is strictly
    bounded and immediately cancelled on measured slip/instability.
    """
    global _passing_phase, _passing_seat, _passing_goal_n
    global _passing_progress_n, _passing_steps, _passing_cooldown

    phase = observation.get("phase")
    if phase != _passing_phase:
        _passing_phase = phase
        _passing_seat = None
        _passing_goal_n = 0.0
        _passing_progress_n = 0.0
        _passing_steps = 0
        _passing_cooldown = 0

    car = observation.get("self") or {}
    if _passing_cooldown > 0:
        _passing_cooldown -= 1

    valid_road = len(rows) >= PASSING["min_preview_rows"]
    half_width = (min(min(row[2], row[3]) for row in rows[:6])
                  if valid_road else 0.0)
    curvature = (max(abs(row[1]) for row in rows[:6])
                 if valid_road else 1.0)
    slipping = bool(car.get("front_sliding") or car.get("rear_sliding"))
    unsafe = (phase != "race" or car.get("status") != "racing"
              or int(_float(car.get("pit_state"), 1.0)) != 0
              or not valid_road or slipping or speed < 15.0
              or half_width < PASSING["minimum_half_width_m"]
              or half_width - abs(n) < PASSING["minimum_wall_clearance_m"]
              or abs(heading) >= .15 or abs(yaw_rate) >= .22
              or curvature >= PASSING["max_continue_curvature"])

    if unsafe:
        # Prefer V4.5's proven lane recentering to continued passing in a
        # slide or while approaching a narrower/curved segment.
        if _passing_seat is not None:
            _passing_cooldown = PASSING["cooldown_steps"]
        _passing_seat = None
        _passing_goal_n = 0.0
        _passing_progress_n = 0.0
        _passing_steps = 0
        return 0.0

    rivals = [r for r in (observation.get("rivals") or [])
              if isinstance(r, dict) and r.get("status") == "racing"]

    # Abort when a second car enters the intended passing lane.
    if _passing_seat is not None:
        blocked = any(
            other.get("seat") != _passing_seat
            and -10. < _float(other.get("gap_m"), -100.) < 16.
            and ("dn" not in other or
                 abs(_float(other.get("dn")) -
                     (_passing_goal_n - n)) < 1.8)
            for other in rivals)
        if blocked:
            _passing_seat = None
            _passing_goal_n = 0.
            _passing_cooldown = PASSING["cooldown_steps"]
    if _passing_seat is not None:
        _passing_steps += 1
        lead = next((r for r in rivals
                     if r.get("seat") == _passing_seat), None)
        lead_gap = _float(lead.get("gap_m"), -100.) if lead else -100.
        if (lead_gap < PASSING["finish_gap_m"] or lead_gap > 48.0
                or _passing_steps > PASSING["maximum_pass_steps"]):
            _passing_seat = None
            _passing_goal_n = 0.0
            _passing_cooldown = PASSING["cooldown_steps"]

    if (_passing_seat is None and _passing_cooldown == 0
            and curvature <= PASSING["max_start_curvature"]
            and abs(n) < 1.05 and abs(heading) < .05
            and abs(yaw_rate) < .10 and speed > 18.0
            and "front_sliding" in car and "rear_sliding" in car
            and "heading_error" in car and "yaw_rate" in car):
        natural_target = _desired_speed(
            observation, rows, wet, n, speed)
        options = []
        for rival in rivals:
            gap = _float(rival.get("gap_m"), -100.)
            dn = _float(rival.get("dn"), 99.)
            if not (isinstance(rival.get("seat"), int)
                    and "dn" in rival and "speed_mps" in rival
                    and PASSING["min_start_gap_m"] < gap
                    < PASSING["max_start_gap_m"]
                    and abs(dn) < PASSING["start_max_relative_lateral_m"]):
                continue
            rival_cap = _float(rival.get("speed_mps"), speed) + max(
                0.0, gap - 10.) * .5
            if natural_target < rival_cap + PASSING[
                    "minimum_speed_advantage_mps"]:
                continue

            # If the rival is just off the centerline, pass on the opposite
            # side. For a nearly central rival choose the wider road side.
            if abs(dn) >= .2:
                side = -1 if dn > 0. else 1
            else:
                side = (1 if min(row[2] for row in rows[:6])
                        > min(row[3] for row in rows[:6]) else -1)
            target_n = side * min(
                PASSING["desired_lateral_offset_m"],
                half_width - PASSING["minimum_wall_clearance_m"])
            # No passing lane if another nearby opponent already occupies it.
            occupied = any(
                other.get("seat") != rival.get("seat")
                and -12. < _float(other.get("gap_m"), -100.) < 25.
                and ("dn" not in other
                     or abs(_float(other.get("dn"), 0.)
                            - (target_n - n)) < 2.0)
                for other in rivals)
            if not occupied:
                options.append((rival_cap, rival.get("seat"), target_n))

        if options:
            _, _passing_seat, _passing_goal_n = min(options)
            _passing_steps = 0

    # Every action sees a bounded target-position change. When the pass has
    # completed, the same ramp returns the target towards the road centre.
    step = (PASSING["offset_step_m_wet"] if wet >= .6
            else PASSING["offset_step_m_dry"])
    delta = _clip(_passing_goal_n - _passing_progress_n, -step, step)
    _passing_progress_n += delta
    return _passing_progress_n


def _longitudinal(observation, rows, wet, speed, n, heading,
                  enable_pilot=True, enable_v45=True, enable_v47=True):
    target = _desired_speed(observation, rows, wet, n, speed,
                            enable_pilot=enable_pilot,
                            enable_v45=enable_v45)
    if enable_pilot and enable_v45 and enable_v47:
        lift = _solo_pace_lift(observation, rows, wet, speed, n, heading)
        if lift:
            target = min(68. - 16. * wet, target + lift)

    # A front-slide flag is an immediate understeer warning. Do not let the
    # more ambitious speed envelope keep asking for the same corner speed.
    car = observation.get("self") or {}
    if car.get("front_sliding"):
        target = min(target, max(8.0, speed * .96))

    # Extra margin for a car already pointing out of its lane.
    if abs(heading) > .18:
        target = min(target, max(8., speed * .83))

    for rival in (observation.get("rivals") or []):
        if not isinstance(rival, dict):
            continue
        gap = _float(rival.get("gap_m"), -1.)
        lateral = _float(rival.get("dn"), 99.)
        if 0. < gap < 45. and abs(lateral) < 2.5:
            other_speed = _float(rival.get("speed_mps"), speed)
            # V4.4 yielding remains untouched for overlapping lanes and
            # close approaches. A separate modest allowance is made for a
            # distant, laterally offset rival in a stable, wide sector.
            rival_cap = max(0., other_speed + max(0., gap - 10.) * .5)
            if (enable_pilot and enable_v45
                    and observation.get("phase") == "race"
                    and car.get("status") == "racing"
                    and int(_float(car.get("pit_state"), 1.)) == 0
                    and rival.get("status") == "racing"
                    and wet < TRAFFIC_PILOT["max_wetness"]
                    and gap > TRAFFIC_PILOT["min_gap_m"]
                    and abs(lateral)
                    >= TRAFFIC_PILOT["min_lateral_separation_m"]
                    and abs(n) < 1.5 and abs(heading) < .055
                    and abs(_float(car.get("yaw_rate"))) < .1
                    and speed > 15.0
                    and "front_sliding" in car and "rear_sliding" in car
                    and not car["front_sliding"] and not car["rear_sliding"]
                    and len(rows) >= 3
                    and (min(min(row[2], row[3]) for row in rows[:3])
                         - abs(n)) > 3.8):
                rival_cap += min(
                    TRAFFIC_PILOT["max_extra_target_mps"],
                    (gap - TRAFFIC_PILOT["min_gap_m"]) * .15)
            target = min(target, rival_cap)

    if speed < 3. and target > 8.:
        return .76, 0., target
    error = target - speed
    if error > 1.7:
        return _clip(.72 + .045 * error, .72, 1.), 0., target
    if error > .3:
        return _clip(.25 + .20 * error, .2, .7), 0., target
    if error < -.4:
        return 0., _clip(.095 * (-error), 0., .9), target
    return .08, 0., target


def _traction_guard(observation, wet, throttle, brake, ers_mode):
    """Limit traction-limited torque and recover it progressively.

    The limiter uses only current public telemetry and short controller
    memory. It does not infer hidden tyre slip ratios or future grip.
    """
    global _traction_throttle_cap, _traction_clean_steps, _traction_phase

    phase = observation.get("phase")
    if phase != _traction_phase:
        _traction_phase = phase
        _traction_throttle_cap = 1.0
        _traction_clean_steps = 6

    car = observation.get("self") or {}
    if (car.get("status") != "racing"
            or int(_float(car.get("pit_state"), 1.)) != 0):
        _traction_throttle_cap = 1.0
        _traction_clean_steps = 6
        return throttle, brake, ers_mode

    yaw = abs(_float(car.get("yaw_rate")))
    yaw_risk = _clip(
        (yaw - TRACTION["yaw_reduction_onset"])
        / TRACTION["yaw_reduction_span"], 0., 1.)

    if bool(car.get("rear_sliding")):
        _traction_clean_steps = 0
        cap = (TRACTION["dry_slide_throttle_cap"] * (1. - wet)
               + TRACTION["wet_slide_throttle_cap"] * wet
               - TRACTION["max_yaw_cap_reduction"] * yaw_risk)
        # Attack immediately; never loosen an existing cap while sliding.
        _traction_throttle_cap = min(_traction_throttle_cap, cap)
        throttle = min(throttle, _traction_throttle_cap)
        ers_mode = min(ers_mode, 1)
    else:
        # Smooth recovery after a slide. 0.035 per 30 Hz decision takes
        # about 0.3-0.4 s to restore a typical wet-weather cap.
        _traction_throttle_cap = min(
            1.0, _traction_throttle_cap + 0.035)
        if _traction_clean_steps < 6:
            _traction_clean_steps += 1
        throttle = min(throttle, _traction_throttle_cap)

        # Avoid jumping directly from ERS 1 to ERS 3 on the first clean tick.
        if _traction_clean_steps <= 2:
            ers_mode = min(ers_mode, 1)
        elif _traction_clean_steps <= 5:
            ers_mode = min(ers_mode, 2)

    return throttle, brake, ers_mode

def init(context):
    """Reset race-specific state for each platform match."""
    global _race_wet_seen, _traction_throttle_cap
    global _traction_clean_steps, _traction_phase
    global _passing_phase, _passing_seat, _passing_goal_n
    global _passing_progress_n, _passing_steps, _passing_cooldown
    _race_wet_seen = False
    _traction_throttle_cap = 1.0
    _traction_clean_steps = 6
    _traction_phase = None
    _passing_phase = None
    _passing_seat = None
    _passing_goal_n = 0.0
    _passing_progress_n = 0.0
    _passing_steps = 0
    _passing_cooldown = 0
    return None


def _pit_action(observation):
    """Request one soft-to-medium stop in a race that has stayed dry.

    The actual pit entry and transit are owned by the simulator. Start
    requesting during lap 2 (zero-based lap == 1), and keep requesting
    until the observation confirms a stop, rather than relying on timing
    a single request at an unknown pit-entry coordinate.
    """
    global _race_wet_seen
    if observation.get("phase") != "race":
        return False, None

    weather = observation.get("weather") or {}
    if (_float(weather.get("track_wetness")) >= 0.5
            or weather.get("condition") == "wet"):
        _race_wet_seen = True
    if _race_wet_seen:
        return False, None

    car = observation.get("self") or {}
    if (car.get("status", "racing") != "racing"
            or int(_float(car.get("pit_state"))) != 0
            or int(_float(car.get("pit_stops"))) >= 1):
        return False, None
    lap = int(_float(car.get("lap")))
    if lap < 1:
        return False, None
    wear = max((_float(v) for v in (car.get("tyre_wear") or [])), default=0.)
    temp = max((_float(v) for v in (car.get("tyre_temp_c") or [])), default=0.)
    if (lap == 1 and wear < V49_PIT["early_wear_threshold"]
            and temp < V49_PIT["hot_temp_threshold_c"]):
        return False, None
    compound = car.get("compound", "soft")
    target = "medium" if compound == "soft" else "soft"
    return True, target


def _bounded_controls(throttle, brake, baseline_throttle, baseline_brake,
                      ref_throttle, ref_brake):
    """Exact V4.6 longitudinal action limits, shared by both candidates."""
    throttle = min(throttle,
                   baseline_throttle + PACE_PILOT["max_extra_throttle"])
    brake = max(brake,
                baseline_brake - PACE_PILOT["max_brake_release"])
    if 0. < brake < PACE_PILOT["brake_deadband"]:
        brake = 0.
    if brake > 0.:
        throttle = 0.
    throttle = min(throttle,
                   ref_throttle + V45_LIMITS["max_extra_throttle_vs_v44"])
    brake = max(brake,
                ref_brake - V45_LIMITS["max_brake_release_vs_v44"])
    if brake > 0.:
        throttle = 0.
    return throttle, brake


def act(observation):
    car = observation.get("self") or {}
    wet = _weather(observation)
    speed = max(0., _float(car.get("speed_mps")))
    n = _float(car.get("n"))
    heading = _float(car.get("heading_error"))
    yaw_rate = _float(car.get("yaw_rate"))
    rows = _road_preview(observation)

    steer = _steering(observation, rows, wet, speed, n, heading, yaw_rate)
    lane_offset = _passing_lane_offset(
        observation, rows, wet, speed, n, heading, yaw_rate)
    if lane_offset:
        proposed_steer = _steering(
            observation, rows, wet, speed, n - lane_offset,
            heading, yaw_rate)
        extra = (PASSING["maximum_abs_steer_change_wet"] if wet >= .6
                 else PASSING["maximum_abs_steer_change_dry"])
        proposed_steer = _clip(proposed_steer, steer - extra, steer + extra)
        actual_steer = _float(car.get("steer")) / STEER_MAX_RAD
        ramp = PARAMS["steer_step"] * (1. - .2 * wet)
        steer = _clip(proposed_steer, actual_steer - ramp,
                      actual_steer + ramp)
    _, _, new_target = _longitudinal(
        observation, rows, wet, speed, n, heading)
    v46_throttle, v46_brake, v46_target = _longitudinal(
        observation, rows, wet, speed, n, heading, enable_v47=False)

    # The V4 throttle mapping has two step thresholds. A small target-speed
    # increase can otherwise trigger a *large* one-step throttle jump.
    # Compare against V4's exact command on the same observation and limit
    # extra throttle/brake release in both dry AND wet conditions.
    baseline_throttle, baseline_brake, _ = _longitudinal(
        observation, rows, wet, speed, n, heading, enable_pilot=False)

    # Compute the frozen V4.4 *pre-traction* command on this very same
    # observation. This is a bounded-action reference, not a second model.
    ref_throttle, ref_brake, _ = _longitudinal(
        observation, rows, wet, speed, n, heading,
        enable_pilot=True, enable_v45=False)
    ref_throttle = min(
        ref_throttle, baseline_throttle + PACE_PILOT["max_extra_throttle"])
    ref_brake = max(
        ref_brake, baseline_brake - PACE_PILOT["max_brake_release"])
    if 0. < ref_brake < PACE_PILOT["brake_deadband"]:
        ref_brake = 0.
    if ref_brake > 0.:
        ref_throttle = 0.

    v46_throttle, v46_brake = _bounded_controls(
        v46_throttle, v46_brake, baseline_throttle, baseline_brake,
        ref_throttle, ref_brake)

    # The *actual improvement* in the target after front-car and slide caps
    # decides whether V4.7 is allowed to relax a V4.6 command. A slow rival
    # that dominates target speed therefore cannot trigger a pace increase.
    # The baseline V4.6 output (including all original bounds) is frozen;
    # the extra pilot can only add 0.10 throttle OR release 0.035 brake.
    target_lift = max(0., new_target - v46_target)
    pilot_fraction = _clip(
        target_lift / SOLO_PACE["max_target_lift_mps"], 0., 1.)
    throttle, brake = v46_throttle, v46_brake
    if pilot_fraction > 1e-10:
        if brake > 0. and speed - v46_target <= 1.7:
            brake = max(0., brake -
                        SOLO_PACE["max_brake_release_vs_v46"]
                        * pilot_fraction)
        elif brake == 0.:
            throttle = min(1., throttle +
                           SOLO_PACE["max_extra_throttle_vs_v46"]
                           * pilot_fraction)

    # V4.8 attack happens *after* all V4.5/V4.6/V4.7 bounded commands.
    # Its extra controls are therefore an independent small, hard-capped
    # deviation from V4.7 on the same observed state. The next decision
    # re-evaluates all road/slide/rival guards; no unbounded speed integral.
    straight_lift = _straight_attack_lift(
        observation, rows, wet, speed, n, heading)
    wet_pass_lift = _wet_passing_lift(
        observation, rows, wet, speed, n, heading)
    attack_lift = max(straight_lift, wet_pass_lift)
    if attack_lift > 1e-9:
        target_throttle, target_brake = _command_for_target(
            new_target + attack_lift, speed)
        dry_factor = 1. - wet
        max_throttle_delta = (
            STRAIGHT_ATTACK["dry_max_extra_throttle"] * dry_factor
            + STRAIGHT_ATTACK["wet_max_extra_throttle"] * wet)
        max_brake_delta = (
            STRAIGHT_ATTACK["dry_max_brake_release"] * dry_factor
            + STRAIGHT_ATTACK["wet_max_brake_release"] * wet)
        max_speed_lift = (STRAIGHT_ATTACK["dry_max_speed_lift_mps"]
                          * dry_factor
                          + STRAIGHT_ATTACK["wet_max_speed_lift_mps"] * wet)
        if wet_pass_lift > straight_lift:
            max_speed_lift = WET_PASS_ATTACK["max_speed_lift_mps"]
        attack_fraction = _clip(
            attack_lift / max(1e-6, max_speed_lift), 0., 1.)
        if brake > 0. and target_brake < brake:
            brake = max(0., brake - min(
                brake - target_brake, max_brake_delta * attack_fraction))
        elif brake <= 0. and target_brake <= 0.:
            throttle = min(1., max(
                throttle, min(target_throttle,
                              throttle + max_throttle_delta
                              * attack_fraction)))

    # V4.9 adds bounded throttle/brake release in medium corners.
    corner_lift = _v49_corner_lift(
        observation, rows, wet, speed, n, heading)
    if corner_lift > 1e-9:
        cand_throttle, cand_brake = _command_for_target(
            new_target + corner_lift, speed)
        fraction = _clip(
            corner_lift / V49_CORNER["max_target_lift_dry_mps"], 0., 1.)
        if brake > 0. and cand_brake < brake:
            brake = max(cand_brake, brake -
                        V49_CORNER["max_brake_release"] * fraction)
        elif brake <= 0. and cand_brake <= 0.:
            throttle = min(1., max(
                throttle, min(cand_throttle,
                              throttle + V49_CORNER["max_extra_throttle"]
                              * fraction)))

    if car.get("status", "racing") != "racing":
        throttle, brake = 0., 0.

    soc = _float(car.get("ers_soc_mj"))
    straight = bool(rows) and max(abs(r[1]) for r in rows[:4]) < .004
    ers_mode = 3 if soc > 1.6 and straight and speed > 20 else (1 if soc > .3 else 0)
    aero_mode = 1 if wet > .3 or not straight else 0
    ers_mode = _v49_ers_mode(
        observation, rows, speed, n, heading, throttle, brake, ers_mode)

    throttle, brake, ers_mode = _traction_guard(
        observation, wet, throttle, brake, ers_mode)

    # Preserve V4's pit timing and tyre waiver, plus V4.2 steering and aero.
    # Traction protection now releases throttle and ERS progressively.
    pit_request, pit_compound = _pit_action(observation)
    return {
        "throttle": float(_clip(throttle, 0., 1.)),
        "brake": float(_clip(brake, 0., 1.)),
        "steer": float(_clip(steer, -1., 1.)),
        "ers_mode": int(ers_mode),
        "aero_mode": int(aero_mode),
        "override": False,
        "aid": False,
        "pit_request": bool(pit_request),
        "pit_compound": pit_compound,
    }
