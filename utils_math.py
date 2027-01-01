"""
Tweenkis - Interpolation math
Unclamped versions, so every blend supports anticipation (< 0) and overshoot (> 1).
"""

from math import acos, cos, pi, sin

from mathutils import Quaternion, Vector


def unclamped_slerp(q1, q2, factor):
    """Spherical interpolation along the shortest path, for any factor.

    The result stays in q1's hemisphere, so keys made from it don't flip sign
    against the previous key.
    """
    q1, q2 = q1.normalized(), q2.normalized()
    dot = q1.dot(q2)
    if dot < 0.0:
        q2, dot = -q2, -dot
    if dot > 0.9995:  # nearly identical: lerp is exact enough
        return (q1 * (1.0 - factor) + q2 * factor).normalized()
    theta = acos(min(dot, 1.0))
    s = sin(theta)
    return (q1 * (sin((1.0 - factor) * theta) / s) + q2 * (sin(factor * theta) / s)).normalized()


def lerp(a, b, factor):
    return tuple(x + (y - x) * factor for x, y in zip(a, b))


def axis_angle_to_quat(value):
    return Quaternion(Vector(value[1:4]), value[0])


def quat_to_axis_angle(q):
    axis, angle = q.to_axis_angle()
    return (angle, axis.x, axis.y, axis.z)


def blend_channel(prop, a, b, factor):
    """Blend one transform channel's values the way its F-Curves would.

    Euler angles are blended per axis: going through quaternions would drop full
    turns (0° → 360° would not move at all) and can flip axes between keys.
    """
    if prop == 'rotation_quaternion':
        return tuple(unclamped_slerp(Quaternion(a), Quaternion(b), factor))
    if prop == 'rotation_axis_angle' and (Vector(a[1:4]) - Vector(b[1:4])).length > 1e-5:
        return quat_to_axis_angle(unclamped_slerp(axis_angle_to_quat(a), axis_angle_to_quat(b), factor))
    return lerp(a, b, factor)


def cosine_falloff(distance_ratio):
    """Smooth weight: 1 at distance 0, 0 at distance 1."""
    if distance_ratio <= 0.0:
        return 1.0
    if distance_ratio >= 1.0:
        return 0.0
    return (cos(distance_ratio * pi) + 1.0) / 2.0
