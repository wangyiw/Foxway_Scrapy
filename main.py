# 提供 fastapi接口
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from setting import settings, ENV
import logging

from app.web.routes import router as web_router
from app.api import router as scraper_router

logger = logging.getLogger(__name__)
# 主应用程序
app = FastAPI(
    title="LingGuang",
    description="LingGuang AI",
    version="0.1.0",
)

app.include_router(web_router)
app.include_router(scraper_router)

# CORS 中间件配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "X-Process-Time"]
)

@app.get("/health")
def health():
    print("Lingguang AI Health check")
    return {"status": "ok"}

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="localhost",
        port=8125,
        reload=False,  # 开发模式下启用热重载
        log_level="info"
    )