"""AGX Racing V11: track-independent preview control pilot.

This is a *model-based controller*, not a trained reinforcement-learning model.
It uses only public observations and does not load a Parkland-specific plan.
The platform result, not a local GPU race, is the intended evaluation.

Version: v11-preview-pilot-20261121
"""

import math


# Keep these six gains explicit for later reward-driven platform tuning.
# Controller first aims to finish; racing pace is deliberately secondary.
PARAMS = {
    "heading_gain": 2.1,
    "yaw_gain": 0.55,
    "lane_gain": 0.95,
    "dry_lat_accel": 10.2,
    "dry_brake_accel": 6.4,
    "steer_step": 0.19,
}

WHEELBASE_M = 3.4
STEER_MAX_RAD = 0.3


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


def _desired_speed(observation, rows, wet, n, speed):
    # Race-car lateral grip with conservatism under wet/unknown conditions.
    lateral = PARAMS["dry_lat_accel"] * (1 - .48 * wet)
    braking = PARAMS["dry_brake_accel"] * (1 - .42 * wet)
    maximum = 68 - 16 * wet
    desired = maximum

    # Backward braking envelope from each preview bend: a car must slow down
    # *before* entering a corner, not after reaching its maximum curvature.
    for distance, curvature, _, _ in rows:
        corner_speed = math.sqrt(lateral / max(abs(curvature), 1e-4))
        available = max(0.0, distance - 7.0)
        cap = math.sqrt(corner_speed * corner_speed + 2 * braking * available)
        desired = min(desired, cap)

    if rows:
        left = min(row[2] for row in rows[:3])
        right = min(row[3] for row in rows[:3])
        safe = (left if n >= 0 else right) - 1.3
        if safe > 0 and abs(n) > safe - .5:
            # Reduce speed when nearly touching a wall, but keep enough
            # forward motion to recover controllability.
            desired = min(desired, max(8., speed * .76))
    return _clip(desired, 7., maximum)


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


def _longitudinal(observation, rows, wet, speed, n, heading):
    target = _desired_speed(observation, rows, wet, n, speed)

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
            # Yield to a close same-lane car rather than cause a collision.
            target = min(target, max(0., other_speed + max(0., gap - 10.) * .5))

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


def init(context):
    """Stateless deterministic policy. Kept for the platform API."""
    return None


def act(observation):
    car = observation.get("self") or {}
    wet = _weather(observation)
    speed = max(0., _float(car.get("speed_mps")))
    n = _float(car.get("n"))
    heading = _float(car.get("heading_error"))
    yaw_rate = _float(car.get("yaw_rate"))
    rows = _road_preview(observation)

    steer = _steering(observation, rows, wet, speed, n, heading, yaw_rate)
    throttle, brake, _ = _longitudinal(observation, rows, wet, speed, n, heading)

    if car.get("status", "racing") != "racing":
        throttle, brake = 0., 0.

    soc = _float(car.get("ers_soc_mj"))
    straight = bool(rows) and max(abs(r[1]) for r in rows[:4]) < .004
    ers_mode = 3 if soc > 1.6 and straight and speed > 20 else (1 if soc > .3 else 0)
    aero_mode = 1 if wet > .3 or not straight else 0

    # Keep the whole nine-field public contract. We intentionally leave
    # pit strategy disabled until multi-track finishing is established.
    return {
        "throttle": float(_clip(throttle, 0., 1.)),
        "brake": float(_clip(brake, 0., 1.)),
        "steer": float(_clip(steer, -1., 1.)),
        "ers_mode": int(ers_mode),
        "aero_mode": int(aero_mode),
        "override": False,
        "aid": False,
        "pit_request": False,
        "pit_compound": None,
    }
