import uvicorn
import sys, time

print("Starting SIE Backend on Windows...")
sys.path.insert(0, ".")
t0 = time.time()
from app.main import app
print(f"App loaded in {time.time()-t0:.1f}s")
uvicorn.run(app, host="0.0.0.0", port=8013, log_level="info")
