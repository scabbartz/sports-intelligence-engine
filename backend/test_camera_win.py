import cv2

for i in range(5):
    cap = cv2.VideoCapture(i)
    if cap.isOpened():
        w = int(cap.get(3))
        h = int(cap.get(4))
        print(f"Camera {i}: {w}x{h}")
        ret, frame = cap.read()
        print(f"  Frame read: {ret}")
        if ret:
            print(f"  Frame shape: {frame.shape}")
        cap.release()
    else:
        cap.release()

print("Done")
