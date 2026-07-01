import sys
print("Python:", sys.version)

try:
    import mediapipe
    print("mediapipe:", mediapipe.__version__)
except ImportError as e:
    print("mediapipe NOT FOUND:", e)

try:
    import cv2
    print("cv2:", cv2.__version__)
except ImportError as e:
    print("cv2 NOT FOUND:", e)

try:
    import numpy
    print("numpy:", numpy.__version__)
except ImportError as e:
    print("numpy NOT FOUND:", e)
