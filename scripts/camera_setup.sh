# ============================================================
# SIE — USB/IP Camera Passthrough (WSL2 ← Windows)
# ============================================================
# This gives your WSL Linux DIRECT access to the laptop webcam
# as a /dev/video* device. OpenCV in WSL will detect it natively.
#
# ONE-TIME SETUP (Windows PowerShell as ADMIN):
# =============================================
#
#   1. Install usbipd-win:
#      winget install usbipd
#
#   2. List your USB devices:
#      usbipd list
#
#   3. Find your webcam (look for "Integrated Camera" or similar).
#      Note its BUSID (e.g., 1-6).
#
#   4. Bind it:
#      usbipd bind --busid 1-6
#
#   5. Attach to WSL:
#      usbipd attach --wsl --busid 1-6
#
# EVERY TIME YOU RESTART WSL (WSL terminal):
# ==========================================
#
#   In WSL, check if camera appears:
#     ls /dev/video*
#
#   If not found, from Windows PowerShell:
#     usbipd attach --wsl --busid <YOUR-BUSID>
#
#   Then verify in WSL:
#     python3 -c "import cv2; cap=cv2.VideoCapture(0); print('Camera ready:', cap.isOpened()); cap.release()"
#
# AFTER SETUP — your camera detection will show real cameras:
#   curl http://localhost:8000/api/v1/cameras/detect
#   → {"cameras": [{"index": 0, "resolution": "1280x720", ...
# ============================================================

echo "USB/IP setup instructions saved. Open this file for step-by-step guide."
