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
from service.mobileSeaarch_v2 import MobileSearch

router = APIRouter(prefix="/api/scraper", tags=["scraper"])

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class ScrapeRequest(BaseModel):
    brands: List[str] = []
    scrapeAllSku: bool = False
    skuFile: Optional[str] = "md/sku.md"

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

class ScraperManager:
    """爬虫管理器，负责管理爬虫任务状态"""
    
    def __init__(self):
        self.scraper: Optional[MobileSearch] = None
        self.task_status = {
            'running': False,
            'progress': 0,
            'total': 0,
            'current_brand': '',
            'message': '未开始',
            'error': None,
            'completed': False,
            'found': 0,
            'skipped': 0,
        }
        self.task_thread: Optional[threading.Thread] = None
        self.lock = threading.Lock()
    
    def start_scraping(self, brands: List[str], scrape_all_sku: bool, sku_file: Optional[str] = None):
        """启动抓取任务"""
        with self.lock:
            if self.task_status['running']:
                return {'success': False, 'message': '已有任务正在运行'}
            
            self.task_status = {
                'running': True,
                'progress': 0,
                'total': 0,
                'current_brand': '',
                'message': '初始化中...',
                'error': None,
                'completed': False,
                'found': 0,
                'skipped': 0,
            }
            
            self.task_thread = threading.Thread(
                target=self._run_scraping_task,
                args=(brands, scrape_all_sku, sku_file),
                daemon=True
            )
            self.task_thread.start()
            
            return {'success': True, 'message': '任务已启动'}
    
    def _run_scraping_task(self, brands: List[str], scrape_all_sku: bool, sku_file: Optional[str]):
        """后台运行抓取任务"""
        try:
            project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            output_dir = os.path.join(project_dir, 'service')
            
            if sku_file:
                sku_file_path = os.path.join(project_dir, sku_file)
            else:
                sku_file_path = None
            
            self.scraper = MobileSearch(output_dir=output_dir, sku_file=sku_file_path)
            
            if scrape_all_sku and sku_file_path:
                self._scrape_by_sku_list(sku_file_path)
            else:
                self._scrape_by_brands(brands)
            
            with self.lock:
                self.task_status['completed'] = True
                self.task_status['running'] = False
                self.task_status['message'] = '抓取完成'
                
        except Exception as e:
            logger.error(f"抓取任务失败: {e}", exc_info=True)
            with self.lock:
                self.task_status['error'] = str(e)
                self.task_status['running'] = False
                self.task_status['message'] = f'抓取失败: {str(e)}'
    
    def _scrape_by_brands(self, brands: List[str]):
        """按品牌抓取"""
        with self.lock:
            self.task_status['message'] = '获取品牌列表...'
        
        self.scraper.done_keys = self.scraper.load_existing_records()
        self.scraper.brand_overrides = self.scraper.load_brand_overrides()
        self.scraper.session = self.scraper.create_session()
        
        manufacturers = self.scraper.get_brands()
        
        target_brands = brands if brands else self.scraper.ALL_BRANDS
        
        with self.lock:
            self.task_status['total'] = len(target_brands)
        
        for idx, brand in enumerate(target_brands, 1):
            with self.lock:
                self.task_status['current_brand'] = brand
                self.task_status['progress'] = idx
                self.task_status['message'] = f'正在抓取 {brand}...'
            
            manufacturer_id = self.scraper.resolve_brand_id(brand, manufacturers)
            if manufacturer_id:
                found, skipped = self.scraper.scrape_brand(brand, manufacturer_id)
                with self.lock:
                    self.task_status['found'] += found
                    self.task_status['skipped'] += skipped
            
            time.sleep(0.5)
        
        self.scraper.convert_csv_to_xlsx()
    
    def _scrape_by_sku_list(self, sku_file_path: str):
        """按SKU列表抓取"""
        with self.lock:
            self.task_status['message'] = '解析SKU文件...'
        
        sku_list = self.scraper.parse_sku_file(sku_file_path)
        
        with self.lock:
            self.task_status['total'] = len(sku_list)
        
        self.scraper.done_keys = self.scraper.load_existing_records()
        self.scraper.brand_overrides = self.scraper.load_brand_overrides()
        self.scraper.session = self.scraper.create_session()
        
        manufacturers = self.scraper.get_brands()
        
        from collections import defaultdict
        skus_by_brand = defaultdict(list)
        for sku in sku_list:
            skus_by_brand[sku['brand']].append(sku)
        
        processed = 0
        for brand, brand_skus in skus_by_brand.items():
            with self.lock:
                self.task_status['current_brand'] = brand
                self.task_status['message'] = f'正在抓取 {brand}...'
            
            manufacturer_id = self.scraper.resolve_brand_id(brand, manufacturers)
            if not manufacturer_id:
                processed += len(brand_skus)
                continue
            
            for sku_info in brand_skus:
                processed += 1
                with self.lock:
                    self.task_status['progress'] = processed
                
                model = sku_info['model']
                storage = sku_info['storage']
                foxway_sku = self.scraper.build_foxway_sku(brand, model, storage)
                
                if foxway_sku in self.scraper.done_keys:
                    with self.lock:
                        self.task_status['skipped'] += 1
                    continue
                
                result = self.scraper.search_specific_sku(manufacturer_id, brand, model, storage)
                if result:
                    price = result.get('price')
                    price_str = str(price) if price is not None else ""
                    sku_clean = foxway_sku.replace(" ", "").lower()
                    record = {
                        "Foxway SKU": foxway_sku,
                        "Foxway Price (Grade A)": price_str,
                        "SKU Clean (Internal)": sku_clean,
                        "Mapping SKU (Message)": "",
                        "SKU Clean (Mapped)": "",
                        "Reference Price (Foxway)": "",
                    }
                    self.scraper.append_record_to_csv(record)
                    self.scraper.done_keys.add(foxway_sku)
                    with self.lock:
                        self.task_status['found'] += 1
                
                time.sleep(0.2)
        
        self.scraper.convert_csv_to_xlsx()
    
    def get_status(self) -> Dict:
        """获取当前任务状态"""
        with self.lock:
            return self.task_status.copy()
    
    def stop_scraping(self):
        """停止抓取任务"""
        with self.lock:
            if self.task_status['running']:
                self.task_status['running'] = False
                self.task_status['message'] = '任务已停止'
                return {'success': True, 'message': '任务已停止'}
            return {'success': False, 'message': '没有正在运行的任务'}

scraper_manager = ScraperManager()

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
        scrape_all_sku = request.scrapeAllSku
        sku_file = request.skuFile if scrape_all_sku else None
        
        result = scraper_manager.start_scraping(brands, scrape_all_sku, sku_file)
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
