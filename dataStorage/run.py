import os
import sys
import uvicorn
from backend.config import settings

if __name__ == "__main__":
    print(f"==================================================")
    print(f" Starting Cloud File Storage System (Nimbus)")
    print(f" Server running at: http://{settings.HOST}:{settings.PORT}")
    print(f" API Documentation: http://{settings.HOST}:{settings.PORT}/docs")
    print(f"==================================================")
    uvicorn.run("backend.main:app", host=settings.HOST, port=settings.PORT, reload=True)
