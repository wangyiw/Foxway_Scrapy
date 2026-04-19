"""
MediaMarkt 手机价格爬虫 - Web API
提供品牌选择、抓取控制、进度查询、文件下载等接口
"""

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
import os
import sys
import threading
import time
from typing import Dict, List, Optional
import logging

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.scraper_manager import scraper_manager

router = APIRouter(prefix="/api/scraper", tags=["scraper"])

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class ScrapeRequest(BaseModel):
    brands: List[str] = []

class ApiResponse(BaseModel):
    success: bool
    message: Optional[str] = None
    error: Optional[str] = None

class BrandsResponse(BaseModel):
    success: bool
    brands: List[str]

class StatusResponse(BaseModel):
    success: bool
    status: Dict

@router.get('/brands', response_model=BrandsResponse)
async def get_brands():
    """获取所有可用品牌列表"""
    try:
        brands = [
            'Apple',
            'Samsung',
            'Oneplus',
            'Google',
            'OPPO',
            'Xiaomi',
            'Motorola',
            'Asus',
            'Realme',
            'ZTE',
            'vivo',
            'TCL',
            'Honor'
        ]
        return BrandsResponse(success=True, brands=brands)
    except Exception as e:
        logger.error(f"获取品牌列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post('/start', response_model=ApiResponse)
async def start_scraping(request: ScrapeRequest):
    """启动抓取任务"""
    try:
        brands = request.brands
        result = scraper_manager.start_scraping(brands)
        return ApiResponse(**result)
    except Exception as e:
        logger.error(f"启动抓取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get('/status', response_model=StatusResponse)
async def get_scraping_status():
    """获取抓取任务状态"""
    try:
        status = scraper_manager.get_status()
        return StatusResponse(success=True, status=status)
    except Exception as e:
        logger.error(f"获取状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post('/stop', response_model=ApiResponse)
async def stop_scraping():
    """停止抓取任务"""
    try:
        result = scraper_manager.stop_scraping()
        return ApiResponse(**result)
    except Exception as e:
        logger.error(f"停止抓取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get('/download/xlsx')
async def download_xlsx():
    """下载XLSX文件"""
    try:
        project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        xlsx_path = os.path.join(project_dir, 'service', 'mobile_prices_out.xlsx')
        
        if not os.path.exists(xlsx_path):
            raise HTTPException(status_code=404, detail='文件不存在，请先运行抓取任务')
        
        return FileResponse(
            path=xlsx_path,
            filename='mobile_prices_out.xlsx',
            media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"下载文件失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# 如果需要独立运行此API（用于测试）
if __name__ == '__main__':
    from fastapi import FastAPI
    import uvicorn
    
    test_app = FastAPI(title="MediaMarkt Mobile Scraper API")
    test_app.include_router(router)
    uvicorn.run(test_app, host='0.0.0.0', port=5000, reload=True)
