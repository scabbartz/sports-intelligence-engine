# Find the bundled MediaPipe pose model
import mediapipe as mp
import os

mp_dir = os.path.dirname(mp.__file__)
print("MediaPipe dir:", mp_dir)

# Check for bundled models
for root, dirs, files in os.walk(mp_dir):
    for f in files:
        if f.endswith('.task') or f.endswith('.tflite'):
            print(os.path.join(root, f))
    if root.count(os.sep) > mp_dir.count(os.sep) + 4:
        break  # don't go too deep
