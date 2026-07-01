"""
Synthetic skeleton + centre-of-gravity data generator (Hermes Task 9.1).

Generates a realistic squat-motion ``(frames, 33, 3)`` skeleton_3d array
(MediaPipe BlazePose landmark layout, millimetres, Z = vertical) plus a
matching ``(frames, 3)`` centre-of-gravity array, for exercising the
metric pipeline without real camera footage.

Test scaffolding only — must never be imported from production code.
"""

import os
import numpy as np

FPS = 15.0
DURATION_SECONDS = 10.0
N_FRAMES = int(FPS * DURATION_SECONDS)
SQUAT_PERIOD_FRAMES = 75.0  # one full squat cycle (down + up)


def _squat_phase(frame: np.ndarray) -> np.ndarray:
    """0 = standing, 1 = full squat depth, oscillating sinusoidally."""
    return 0.5 * (1.0 - np.cos(2.0 * np.pi * frame / SQUAT_PERIOD_FRAMES))


def generate_squat_skeleton(n_frames: int = N_FRAMES, seed: int = 42) -> np.ndarray:
    """Generate a (n_frames, 33, 3) synthetic squat skeleton in mm."""
    frame = np.arange(n_frames, dtype=np.float64)
    sp = _squat_phase(frame)  # (N,)

    hip_z = 900.0 - 400.0 * sp
    knee_y = 20.0 + 100.0 * sp
    knee_z = 480.0 - 100.0 * sp
    shoulder_y = 150.0 * sp
    shoulder_z = 1450.0 - 400.0 * sp

    skeleton = np.zeros((n_frames, 33, 3), dtype=np.float64)

    def _set(idx: int, x, y, z) -> None:
        skeleton[:, idx, 0] = x
        skeleton[:, idx, 1] = y
        skeleton[:, idx, 2] = z

    # Ankles (fixed, feet planted)
    _set(27, -100.0, 0.0, 50.0)
    _set(28, 100.0, 0.0, 50.0)
    # Heels / foot index near ankles
    _set(29, -100.0, -60.0, 30.0)
    _set(30, 100.0, -60.0, 30.0)
    _set(31, -100.0, 120.0, 20.0)
    _set(32, 100.0, 120.0, 20.0)

    # Knees
    _set(25, -110.0, knee_y, knee_z)
    _set(26, 110.0, knee_y, knee_z)

    # Hips
    _set(23, -90.0, 0.0, hip_z)
    _set(24, 90.0, 0.0, hip_z)

    # Shoulders
    _set(11, -180.0, shoulder_y, shoulder_z)
    _set(12, 180.0, shoulder_y, shoulder_z)

    # Elbows / wrists (arms hanging at sides)
    _set(13, -180.0, shoulder_y, shoulder_z - 300.0)
    _set(14, 180.0, shoulder_y, shoulder_z - 300.0)
    _set(15, -180.0, shoulder_y, shoulder_z - 550.0)
    _set(16, 180.0, shoulder_y, shoulder_z - 550.0)
    # Hands (pinky/index/thumb) near wrists
    for idx in (17, 19, 21):
        _set(idx, -180.0, shoulder_y, shoulder_z - 560.0)
    for idx in (18, 20, 22):
        _set(idx, 180.0, shoulder_y, shoulder_z - 560.0)

    # Head / face landmarks near the nose
    _set(0, 0.0, shoulder_y - 20.0, shoulder_z + 200.0)
    face_offsets = (
        (-20.0, -20.0, 195.0), (-30.0, -20.0, 195.0), (-40.0, -20.0, 190.0),
        (20.0, -20.0, 195.0), (30.0, -20.0, 195.0), (40.0, -20.0, 190.0),
        (-50.0, -10.0, 180.0), (50.0, -10.0, 180.0),
        (-15.0, -30.0, 175.0), (15.0, -30.0, 175.0),
    )
    for idx, (dx, dy, dz) in zip(range(1, 11), face_offsets):
        _set(idx, dx, shoulder_y + dy, shoulder_z + dz)

    # Small per-landmark noise for realism
    rng = np.random.default_rng(seed)
    skeleton += rng.normal(0.0, 1.0, size=skeleton.shape)

    return skeleton


def generate_center_of_mass(n_frames: int = N_FRAMES, seed: int = 7) -> np.ndarray:
    """Generate a (n_frames, 3) synthetic centre-of-gravity trajectory in mm."""
    frame = np.arange(n_frames, dtype=np.float64)
    sp = _squat_phase(frame)

    hip_z = 900.0 - 400.0 * sp
    shoulder_y = 150.0 * sp
    shoulder_z = 1450.0 - 400.0 * sp
    ankle_z = 50.0

    cog = np.zeros((n_frames, 3), dtype=np.float64)
    # Lateral sway
    cog[:, 0] = 5.0 * np.sin(2.0 * np.pi * frame / 20.0)
    # Forward/back follows shoulder lean
    cog[:, 1] = 0.3 * shoulder_y
    # Vertical: weighted blend of hip / shoulder / ankle height
    cog[:, 2] = 0.5 * hip_z + 0.3 * shoulder_z + 0.2 * ankle_z

    rng = np.random.default_rng(seed)
    cog += rng.normal(0.0, 0.5, size=cog.shape)

    return cog


def write_synthetic_session_data(storage_dir: str) -> None:
    """Write skeleton_3d.npy and center_of_mass.npy into *storage_dir*."""
    os.makedirs(storage_dir, exist_ok=True)
    np.save(os.path.join(storage_dir, "skeleton_3d.npy"), generate_squat_skeleton())
    np.save(os.path.join(storage_dir, "center_of_mass.npy"), generate_center_of_mass())
