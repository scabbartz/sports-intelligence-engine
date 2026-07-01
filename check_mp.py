import sys
print("Python:", sys.version)

import mediapipe as mp
print("mediapipe:", mp.__version__)
print("dir:", [x for x in dir(mp) if not x.startswith('_')][:20])

# Try different import styles
try:
    from mediapipe import solutions
    print("mediapipe.solutions: OK")
    print("  has pose:", hasattr(solutions, 'pose'))
except Exception as e:
    print(f"mediapipe.solutions: FAIL - {e}")

try:
    from mediapipe.python.solutions import pose
    print("mediapipe.python.solutions.pose: OK")
except Exception as e:
    print(f"mediapipe.python.solutions.pose: FAIL - {e}")

try:
    from mediapipe.tasks.python.vision import PoseLandmarker
    print("PoseLandmarker: OK")
except Exception as e:
    print(f"PoseLandmarker: FAIL - {e}")
