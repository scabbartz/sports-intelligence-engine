# Quick camera test — run after venv setup
$VenvPython = ".\venv-win\Scripts\python.exe"
& $VenvPython -c @"
import cv2
for i in range(5):
    cap = cv2.VideoCapture(i)
    if cap.isOpened():
        w = int(cap.get(3)); h = int(cap.get(4))
        print(f'Camera {i}: {w}x{h}')
        cap.release()
    else:
        cap.release()
print('Done')
"@
