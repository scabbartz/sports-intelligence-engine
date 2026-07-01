"""
Windows Webcam Capture Tool for SIE
====================================
Run this from Windows (PowerShell or CMD) to capture webcam video
and save it to the shared project folder for WSL processing.

Usage:
    python capture_webcam.py                 # default: camera 0, 10 sec, squat
    python capture_webcam.py --cam 1 --duration 15 --name jump_test

Requirements (on Windows):
    pip install opencv-python
"""

import argparse
import os
import time
from datetime import datetime

import cv2

# Shared folder — visible from both Windows and WSL
PROJECT_DIR = r"C:\Users\Admin\Documents\Khelo Tech Projects\motion_capture\sie\recordings"
os.makedirs(PROJECT_DIR, exist_ok=True)


def capture_webcam(camera_index: int = 0, duration: float = 10.0, name: str = "session"):
    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        print(f"ERROR: Cannot open camera {camera_index}")
        print("Try: --cam 0 for built-in webcam")
        return None

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        fps = 30.0

    print(f"Camera {camera_index}: {width}x{height} @ {fps}fps")
    print(f"Recording for {duration} seconds...")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = os.path.join(PROJECT_DIR, f"cam{camera_index}_{name}_{timestamp}.mp4")

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

    start = time.time()
    frame_count = 0

    while time.time() - start < duration:
        ret, frame = cap.read()
        if not ret:
            break
        writer.write(frame)
        frame_count += 1

        elapsed = time.time() - start
        remaining = duration - elapsed
        if frame_count % 30 == 0:
            print(f"  {remaining:.0f}s remaining...", end="\r")

    writer.release()
    cap.release()

    actual_duration = time.time() - start
    print(f"\nDone! {frame_count} frames in {actual_duration:.1f}s")
    print(f"Saved to: {output_path}")
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SIE Webcam Capture")
    parser.add_argument("--cam", type=int, default=0, help="Camera index (default: 0)")
    parser.add_argument("--duration", type=float, default=10.0, help="Recording duration in seconds")
    parser.add_argument("--name", type=str, default="session", help="Name prefix for the file")
    args = parser.parse_args()

    capture_webcam(args.cam, args.duration, args.name)
