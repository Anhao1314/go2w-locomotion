"""Minimal deterministic L3 Mission Gate for VHA Contract v1 (P0-3).

P0-3 intentionally disables auto-REPAIR: the gate returns only ACCEPT or REJECT.
It checks schema/unit bounds, velocity/angular-velocity envelopes, stage order,
reachable geometry, and total distance/duration constraints.
"""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from .contracts import (
    CONTRACT_VERSION,
    GroundedPlan,
    GroundedStep,
    MissionConstraints,
    MissionIR,
    MissionStep,
    Pose2D,
)

ALLOWED_SKILLS = ("forward_distance", "turn_angle", "goto_waypoint", "wait", "stop")
MOTION_SKILLS = ("forward_distance", "turn_angle", "goto_waypoint")
MAX_VX_MPS = 1.0
MAX_WZ_RADPS = 1.0
MAX_ABS_ANGLE_DEG = 360.0
DEFAULT_VX_MPS = 0.5
DEFAULT_WZ_DEGPS = 57.29577951308232  # 1.0 rad/s


def _norm_deg(angle: float) -> float:
    return (angle + 180.0) % 360.0 - 180.0


def _finite(value: Optional[float]) -> bool:
    return value is not None and math.isfinite(float(value))


class MissionGate:
    """Static L3 gate: MissionIR -> GroundedPlan (ACCEPT/REJECT only)."""

    def validate(
        self,
        mission: MissionIR,
        constraints: Optional[MissionConstraints] = None,
    ) -> GroundedPlan:
        reasons: List[str] = []
        use_constraints = constraints or mission.constraints
        if mission.contract_version != CONTRACT_VERSION:
            reasons.append("CONTRACT_VERSION")
        if not mission.mission_id:
            reasons.append("MISSION_ID")
        if mission.robot_id != "go2_sim":
            reasons.append("ROBOT_ID")
        if mission.frame != "odom":
            reasons.append("FRAME")
        if not mission.steps:
            reasons.append("EMPTY_STEPS")

        pose = mission.initial_pose
        grounded: List[GroundedStep] = []
        total_distance = 0.0
        total_duration = 0.0
        seen_stop = False

        def add_stop(index: int, step: MissionStep) -> None:
            nonlocal pose
            grounded.append(
                GroundedStep(
                    index=index,
                    source_id=step.id,
                    skill=step.skill,
                    start_pose=pose,
                    end_pose=pose,
                    distance_m=0.0,
                    angle_deg=0.0,
                    duration_s=0.0,
                )
            )

        for index, step in enumerate(mission.steps):
            skill = step.skill
            if skill not in ALLOWED_SKILLS:
                reasons.append("UNKNOWN_SKILL")
                continue
            if seen_stop and skill in MOTION_SKILLS:
                reasons.append("MOTION_AFTER_STOP")
                continue

            if skill == "stop":
                if seen_stop:
                    reasons.append("DUPLICATE_STOP")
                seen_stop = True
                add_stop(index, step)
                continue

            if skill == "wait":
                duration = step.duration_s
                if not _finite(duration) or float(duration) < 0.0:
                    reasons.append("WAIT_DURATION")
                    continue
                d = float(duration)  # type: ignore[arg-type]
                total_duration += d
                grounded.append(
                    GroundedStep(
                        index=index,
                        source_id=step.id,
                        skill=skill,
                        start_pose=pose,
                        end_pose=pose,
                        duration_s=d,
                    )
                )
                continue

            if skill == "forward_distance":
                distance = step.distance_m
                if not _finite(distance) or float(distance) <= 0.0:
                    reasons.append("DISTANCE_RANGE")
                    continue
                vx = float(step.vx_max_mps) if step.vx_max_mps is not None else DEFAULT_VX_MPS
                if not math.isfinite(vx) or vx <= 0.0 or vx > MAX_VX_MPS:
                    reasons.append("VX_LIMIT")
                dist = float(distance)  # type: ignore[arg-type]
                yaw = math.radians(pose.yaw_deg)
                end_pose = Pose2D(
                    x=pose.x + dist * math.cos(yaw),
                    y=pose.y + dist * math.sin(yaw),
                    yaw_deg=pose.yaw_deg,
                )
                duration = dist / max(vx, 1e-6)
                total_distance += dist
                total_duration += duration
                grounded.append(
                    GroundedStep(
                        index=index,
                        source_id=step.id,
                        skill=skill,
                        start_pose=pose,
                        end_pose=end_pose,
                        distance_m=dist,
                        duration_s=duration,
                        vx_used_mps=vx,
                    )
                )
                pose = end_pose
                continue

            if skill == "turn_angle":
                angle = step.angle_deg
                if not _finite(angle):
                    reasons.append("ANGLE_RANGE_UNIT")
                    continue
                angle_deg = float(angle)  # type: ignore[arg-type]
                if abs(angle_deg) > MAX_ABS_ANGLE_DEG:
                    reasons.append("ANGLE_RANGE_UNIT")
                wz_degps = (
                    float(step.wz_max_degps)
                    if step.wz_max_degps is not None
                    else DEFAULT_WZ_DEGPS
                )
                if not math.isfinite(wz_degps) or wz_degps <= 0.0 or math.radians(wz_degps) > MAX_WZ_RADPS:
                    reasons.append("WZ_LIMIT")
                duration = abs(math.radians(angle_deg)) / max(math.radians(wz_degps), 1e-9)
                end_pose = Pose2D(
                    x=pose.x,
                    y=pose.y,
                    yaw_deg=_norm_deg(pose.yaw_deg + angle_deg),
                )
                total_duration += duration
                grounded.append(
                    GroundedStep(
                        index=index,
                        source_id=step.id,
                        skill=skill,
                        start_pose=pose,
                        end_pose=end_pose,
                        angle_deg=angle_deg,
                        duration_s=duration,
                        wz_used_degps=wz_degps,
                    )
                )
                pose = end_pose
                continue

            if skill == "goto_waypoint":
                target = step.target
                if target is None or not all(
                    math.isfinite(float(v)) for v in (target.x, target.y, target.yaw_deg)
                ):
                    reasons.append("TARGET_REQUIRED")
                    continue
                if use_constraints.geofence is not None:
                    gf = use_constraints.geofence
                    if not (gf.xmin <= target.x <= gf.xmax and gf.ymin <= target.y <= gf.ymax):
                        reasons.append("GEOFENCE_VIOLATION")
                for obstacle in use_constraints.obstacles:
                    if math.hypot(target.x - obstacle.x, target.y - obstacle.y) < obstacle.radius_m:
                        reasons.append("OBSTACLE_COLLISION")
                        break
                dx = target.x - pose.x
                dy = target.y - pose.y
                dist = math.hypot(dx, dy)
                heading_deg = math.degrees(math.atan2(dy, dx)) if dist > 1e-9 else pose.yaw_deg
                vx = float(step.vx_max_mps) if step.vx_max_mps is not None else DEFAULT_VX_MPS
                if not math.isfinite(vx) or vx <= 0.0 or vx > MAX_VX_MPS:
                    reasons.append("VX_LIMIT")
                wz_degps = (
                    float(step.wz_max_degps)
                    if step.wz_max_degps is not None
                    else DEFAULT_WZ_DEGPS
                )
                if not math.isfinite(wz_degps) or wz_degps <= 0.0 or math.radians(wz_degps) > MAX_WZ_RADPS:
                    reasons.append("WZ_LIMIT")
                turn_deg = _norm_deg(heading_deg - pose.yaw_deg)
                end_yaw = target.yaw_deg if target.yaw_deg != 0.0 else heading_deg
                duration = dist / max(vx, 1e-6) + abs(math.radians(turn_deg)) / max(
                    math.radians(wz_degps), 1e-9
                )
                total_distance += dist
                total_duration += duration
                end_pose = Pose2D(x=target.x, y=target.y, yaw_deg=end_yaw)
                grounded.append(
                    GroundedStep(
                        index=index,
                        source_id=step.id,
                        skill=skill,
                        start_pose=pose,
                        end_pose=end_pose,
                        distance_m=dist,
                        angle_deg=turn_deg,
                        duration_s=duration,
                        vx_used_mps=vx,
                        wz_used_degps=wz_degps,
                    )
                )
                pose = end_pose
                continue

        if not math.isfinite(use_constraints.max_total_distance_m) or total_distance > use_constraints.max_total_distance_m:
            reasons.append("TOTAL_DISTANCE_LIMIT")
        if not math.isfinite(use_constraints.max_duration_s) or total_duration > use_constraints.max_duration_s:
            reasons.append("TOTAL_DURATION_LIMIT")
        if use_constraints.required_final_stop and (
            not mission.steps or mission.steps[-1].skill != "stop"
        ):
            reasons.append("FINAL_STOP_REQUIRED")

        if reasons:
            # Preserve first-seen order while deduplicating.
            unique_reasons = tuple(dict.fromkeys(reasons))
            return GroundedPlan(
                mission_id=mission.mission_id,
                verdict="REJECT",
                reason_codes=unique_reasons,
                steps=(),
                total_distance_m=0.0,
                total_duration_s=0.0,
                end_pose=mission.initial_pose,
                contract_version=CONTRACT_VERSION,
            )
        return GroundedPlan(
            mission_id=mission.mission_id,
            verdict="ACCEPT",
            reason_codes=(),
            steps=tuple(grounded),
            total_distance_m=float(total_distance),
            total_duration_s=float(total_duration),
            end_pose=pose,
            contract_version=CONTRACT_VERSION,
        )