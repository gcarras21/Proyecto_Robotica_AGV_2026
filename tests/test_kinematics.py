"""Regresiones de IK y continuidad, sin comunicación ni robot físico."""
import os
import sys
import itertools
import math
import random

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import numpy as np
import pytest

from config import JOINT_LIMITS
from src.core.kinematics import Kinematics
from src.core.path_planner import RRT


@pytest.fixture
def kin():
    return Kinematics()


@pytest.mark.parametrize('target', [(150, 0, 50, 45), (100, 0, 0, 90),
                                  (300, 0, 50, 90), (1000, 0, 0, 0)])
def test_rejects_wrong_position_or_orientation(kin, target):
    assert kin.inverse_kinematics_iterative(*target) is None


@pytest.mark.parametrize('angles', [(0, 45, 60, 60), (0, 60, 45, 45),
                                  (180, 90, 0, 90), (-180, 90, 0, 90),
                                  (-170, 180, 160, 170), (90, 0, 0, 0)])
def test_same_pose_keeps_current_branch(kin, angles):
    target = kin.get_ee_pose(*angles)
    solution = kin.inverse_kinematics_iterative(*target, *angles)
    assert solution == pytest.approx(angles, abs=1e-5)


def test_roundtrip_through_full_joint_space(kin):
    rng = random.Random(821)
    for _ in range(500):
        angles = (rng.uniform(-180, 180), *(rng.uniform(0, 180) for _ in range(3)))
        target = kin.get_ee_pose(*angles)
        solution = kin.inverse_kinematics(*target, seed=angles)
        assert solution is not None, (angles, target)
        assert kin.valid_joint_angles(solution)
        assert solution == pytest.approx(angles, abs=1e-4)
        assert kin.get_ee_pose(*solution) == pytest.approx(target, abs=1e-5)


def test_exact_solutions_never_relax_limits(kin):
    for angles in itertools.product((-180, 0, 180), (0, 90, 180), (0, 90, 180), (0, 90, 180)):
        solutions = kin.inverse_kinematics_solutions(*kin.get_ee_pose(*angles), seed=angles)
        assert solutions
        assert all(kin.valid_joint_angles(q) for q in solutions)
    # Reproducción del hombro -1° que antes era aceptado.
    target = kin.get_ee_pose(0, -1, 0, 90)
    assert kin.inverse_kinematics_iterative(*target) is None


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), -float('inf')])
@pytest.mark.parametrize('index', range(4))
def test_nonfinite_target_is_rejected(kin, bad, index):
    target = list(kin.get_ee_pose(0, 90, 0, 90))
    target[index] = bad
    assert kin.inverse_kinematics_iterative(*target) is None


def test_dls_fallback_must_satisfy_both_tolerances(kin, monkeypatch):
    target = kin.get_ee_pose(0, 45, 60, 60)
    monkeypatch.setattr(kin, 'inverse_kinematics', lambda *args, **kwargs: None)
    solution = kin.inverse_kinematics_iterative(*target, 0, 45, 60, 60)
    assert solution is not None
    assert kin.solution_within_tolerance(solution, target)
    monkeypatch.setattr(kin, 'inverse_kinematics_dls', lambda *args, **kwargs: (0, 45, 60, 0, 0, 60))
    assert kin.inverse_kinematics_iterative(*target) is None


def test_submillimeter_jog_preserves_pitch_and_accumulates(kin):
    angles = (0, 90, 20, 70)
    origin = kin.get_ee_pose(*angles)
    for i in range(40):
        solution = kin.inverse_kinematics_jog(angles, 0.05, 0, 0)
        assert solution is not None
        assert max(abs(a-b) for a, b in zip(solution, angles)) <= 8
        angles = solution
        pose = kin.get_ee_pose(*angles)
        assert pose == pytest.approx((origin[0] + (i+1)*0.05, *origin[1:]), abs=1e-5)


def test_jog_does_not_jump_across_base_hard_stop(kin):
    angles = (179.9, 45, 60, 60)
    solution = kin.inverse_kinematics_jog(angles, 0, -10, 0)
    assert solution is None or max(abs(a-b) for a, b in zip(solution, angles)) <= 8


def test_transform_chain_matches_tcp(kin):
    angles = (-30, 45, 60, 60, 120)
    transforms = kin.get_dh_matrices(*angles)
    chain = np.eye(4)
    for name in ('T01', 'T12', 'T23', 'T34', 'T45'):
        chain = chain @ transforms[name]
    np.testing.assert_allclose(chain, transforms['T05'], atol=1e-8)
    np.testing.assert_allclose(chain[:3, 3], kin.get_ee_pose(*angles)[:3], atol=1e-8)
    np.testing.assert_allclose(chain[:3, :3].T @ chain[:3, :3], np.eye(3), atol=1e-8)


def test_rrt_accepts_negative_base_and_densifies():
    class FreeSpace:
        def is_collision(self, *angles):
            return False
    planner = RRT(FreeSpace())
    start, goal = (-90, 45, 60, 60), (-100, 50, 65, 70)
    path = planner.interpolate_path(planner.plan(start, goal))
    assert path[0] == start and path[-1] == goal
    assert all(planner._within_limits(q) for q in path)
    assert all(max(abs(a-b) for a, b in zip(q1, q2)) <= 2.00001 for q1, q2 in zip(path, path[1:]))
    assert planner.plan(start, (-181, 50, 65, 70)) is None


@pytest.mark.parametrize('base', [-170,-90,-30,0,30,90,170])
def test_local_jog_rotates_base_at_home_without_reaching_side_limit(kin, base):
    current = (base,90,0,90)
    pose = kin.get_ee_pose(*current)
    for direction in (-1.5,1.5):
        solution = kin.inverse_kinematics_jog_local(current,0,direction,0)
        assert solution == (base + direction,90,0,90)
        actual = kin.get_ee_pose(*solution)
        assert math.hypot(*actual[:2]) == pytest.approx(math.hypot(*pose[:2]))
        assert actual[2:] == pytest.approx(pose[2:])


def test_local_jog_uses_current_heading_and_stops_at_base_limits(kin):
    current = (90,45,60,60)
    pose = kin.get_ee_pose(*current)
    solution = kin.inverse_kinematics_jog_local(current,0.1,0,0)
    assert solution is not None
    actual = kin.get_ee_pose(*solution)
    assert actual == pytest.approx((pose[0],pose[1]+0.1,*pose[2:]), abs=1e-5)
    assert kin.inverse_kinematics_jog_local((179.5,90,0,90),0,1.5,0)[0] == 180
    assert kin.inverse_kinematics_jog_local((-179.5,90,0,90),0,-1.5,0)[0] == -180


if __name__ == '__main__':
    pytest.main([__file__])
