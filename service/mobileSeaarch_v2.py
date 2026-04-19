"""
MediaMarkt 手机价格爬虫（API版 - 类结构重构版）

功能：
1) 通过后端 wp-json API 获取数据
2) 支持按品牌抓取，可配置抓取全部或指定品牌
3) 自动重试和异常兜底机制
4) 类结构设计，便于扩展和调用
"""

from __future__ import annotations

from curl_cffi import requests as cffi_requests
import csv
import json
import os
import re
import time
from typing import Dict, List, Optional, Set, Union
from bs4 import BeautifulSoup
from openpyxl import Workbook
import logging

logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)


class MobileSearch:
    """MediaMarkt FoxWay 手机价格爬虫"""
    
    # 常量配置
    BASE_URL = "https://vendermovil.mediamarkt.es/standard-trade-in/"
    GRADING_URL = "https://vendermovil.mediamarkt.es/trade-in-grading/"
    API_BASE = "https://vendermovil.mediamarkt.es/wp-json/api/v1/"
    GROUP_SMARTPHONES = 1
    
    CSV_COLUMNS = [
        "Foxway SKU",
        "Foxway Price (Grade A)",
        "SKU Clean (Internal)",
        "Mapping SKU (Message)",
        "SKU Clean (Mapped)",
        "Reference Price (Foxway)",
    ]
    
    HEADERS = {
        "Content-Language": "es",
        "Referer": BASE_URL,
        "Origin": "https://vendermovil.mediamarkt.es",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    }
    
    GET_WARMUP_HEADERS = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
    }
    
    API_POST_HEADERS = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json;charset=UTF-8",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
    }
    
    ALL_BRANDS = [
        "Apple", "Samsung", "Oneplus", "Google", "OPPO", "Xiaomi",
        "Motorola", "Asus", "Realme", "ZTE", "vivo", "TCL", "Honor",
    ]
    
    def __init__(self, output_dir: str = None, proxy_http: str = None, proxy_https: str = None, sku_file: str = None):
        """
        初始化爬虫
        
        Args:
            output_dir: 输出目录，默认为脚本所在目录
            proxy_http: HTTP代理地址
            proxy_https: HTTPS代理地址
            sku_file: SKU列表文件路径（可选，用于按顺序抓取）
        """
        self.script_dir = output_dir or os.path.dirname(os.path.abspath(__file__))
        self.output_csv = os.path.join(self.script_dir, "mobile_prices_out.csv")
        self.output_xlsx = os.path.join(self.script_dir, "mobile_prices_out.xlsx")
        self.brand_overrides_file = os.path.join(self.script_dir, "brand_overrides.json")
        self.sku_file = sku_file
        
        self.proxy_http = proxy_http or os.getenv("HTTP_PROXY", "").strip()
        self.proxy_https = proxy_https or os.getenv("HTTPS_PROXY", "").strip()
        
        self.session = None
        self.done_keys: Set[str] = set()
        self.brand_overrides: Dict[str, int] = {}
        self.csv_header_written = os.path.exists(self.output_csv)
        self.search_delay_seconds = 0.05
        self.current_records: List[Dict[str, str]] = []
        
        # 批量写入缓存（当前默认即时写入，保留字段以兼容旧逻辑）
        self.write_buffer: List[Dict[str, str]] = []
        self.buffer_size = 50
        
    def _normalize_brand_name(self, name: str) -> str:
        """标准化品牌名称"""
        return re.sub(r"\s+", " ", (name or "").strip()).lower()
    
    def _merged_headers(self, extra: dict) -> dict:
        """合并请求头"""
        base = {}
        try:
            base.update(getattr(self.session, "headers", {}) or {})
        except Exception:
            pass
        if extra:
            base.update(extra)
        return base
    
    def load_brand_overrides(self) -> Dict[str, int]:
        """加载品牌ID补齐配置"""
        if not os.path.exists(self.brand_overrides_file):
            return {}
        
        try:
            with open(self.brand_overrides_file, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
            
            out: Dict[str, int] = {}
            for k, v in data.items():
                if v is None:
                    continue
                sv = str(v).strip()
                if sv.isdigit():
                    out[self._normalize_brand_name(k)] = int(sv)
            return out
        except Exception as e:
            logger.error(f"读取品牌补齐配置失败: {e}")
            return {}
    
    def build_foxway_sku(self, brand: str, model: str, storage: str) -> str:
        """构建 Foxway SKU 格式"""
        brand = (brand or "").strip()
        model = (model or "").strip()
        storage = (storage or "").strip()
        
        if not model:
            return brand
        
        model_clean = re.sub(r'\s*\d+\s*(?:GB|TB)(?:\s*\([^)]+\))?\s*$', '', model, flags=re.I).strip()
        
        model_norm = self._normalize_brand_name(model_clean)
        brand_norm = self._normalize_brand_name(brand)
        
        if brand and brand_norm not in model_norm:
            sku = f"{brand} {model_clean}".strip()
        else:
            sku = model_clean
        
        if storage:
            sku = f"{sku} {storage}".strip()
        
        sku = re.sub(r"\s+", " ", sku).strip()
        return sku
    
    def load_existing_records(self) -> Set[str]:
        """加载已完成的记录（断点续爬）"""
        done: Set[str] = set()
        if not os.path.exists(self.output_csv):
            return done
        
        try:
            with open(self.output_csv, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    price = (row.get("Foxway Price (Grade A)", "") or "").strip()
                    sku = (row.get("Foxway SKU", "") or "").strip()
                    if price and sku:
                        done.add(sku)
            logger.info(f"已加载 {len(done)} 条有效历史记录")
        except Exception as e:
            logger.error(f"读取历史记录失败: {e}")
        
        return done

    def reset_current_task(self) -> None:
        """重置当前任务输出状态"""
        self.done_keys = set()
        self.current_records = []
        self.write_buffer = []
        self.csv_header_written = False

        for file_path in [self.output_csv, self.output_xlsx]:
            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except PermissionError as e:
                    logger.error(f"删除旧文件失败（文件被占用）: {e}")
                    raise
                except Exception as e:
                    logger.error(f"删除旧文件失败: {e}")
                    raise
    
    def append_record_to_csv(self, record: Dict[str, str]) -> None:
        """追加单条记录到CSV（即时写入）"""
        normalized_record = {k: record.get(k, "") for k in self.CSV_COLUMNS}
        self.current_records.append(normalized_record)

        max_retries = 3
        for attempt in range(max_retries):
            try:
                with open(self.output_csv, "a", newline="", encoding="utf-8-sig") as f:
                    writer = csv.DictWriter(f, fieldnames=self.CSV_COLUMNS)
                    if not self.csv_header_written:
                        writer.writeheader()
                        self.csv_header_written = True
                    writer.writerow(normalized_record)
                return
            except PermissionError as e:
                if attempt < max_retries - 1:
                    logger.warning(f"文件被占用，等待重试 ({attempt + 1}/{max_retries}): {e}")
                    time.sleep(1)
                else:
                    logger.error(f"保存记录失败（文件被占用），请关闭CSV文件: {e}")
            except Exception as e:
                logger.error(f"保存记录失败: {e}")
                if self.current_records:
                    self.current_records.pop()
                return
    
    def flush_buffer(self) -> None:
        """刷新缓冲区到文件"""
        if not self.write_buffer:
            return
        
        file_exists = os.path.exists(self.output_csv)
        max_retries = 3
        
        for attempt in range(max_retries):
            try:
                with open(self.output_csv, "a", newline="", encoding="utf-8-sig") as f:
                    writer = csv.DictWriter(f, fieldnames=self.CSV_COLUMNS)
                    if not file_exists:
                        writer.writeheader()
                        file_exists = True
                    
                    for record in self.write_buffer:
                        writer.writerow({k: record.get(k, "") for k in self.CSV_COLUMNS})
                
                logger.info(f"成功写入 {len(self.write_buffer)} 条记录")
                self.write_buffer.clear()
                break
            except PermissionError as e:
                if attempt < max_retries - 1:
                    logger.warning(f"文件被占用，等待重试 ({attempt + 1}/{max_retries}): {e}")
                    time.sleep(2)
                else:
                    logger.error(f"保存记录失败（文件被占用），请关闭CSV文件: {e}")
            except Exception as e:
                logger.error(f"保存记录失败: {e}")
                break
    
    def convert_csv_to_xlsx(self) -> None:
        """将当前任务结果转换为XLSX"""
        if not self.current_records:
            logger.warning("当前任务没有可导出的记录，跳过XLSX转换")
            return
        
        try:
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.title = "mobile_prices"
            worksheet.append(self.CSV_COLUMNS)

            for record in self.current_records:
                worksheet.append([record.get(column, "") for column in self.CSV_COLUMNS])
            
            workbook.save(self.output_xlsx)
            logger.info(f"已生成 XLSX: {self.output_xlsx}")
        except Exception as e:
            logger.error(f"CSV转换XLSX失败: {e}")
    
    def api_post(self, endpoint: str, data: dict, max_retries: int = 3):
        """
        调用后端API（带重试机制）
        
        Args:
            endpoint: API端点
            data: 请求数据
            max_retries: 最大重试次数
        """
        url = self.API_BASE + endpoint
        last_err = None
        retry_403_count = 0
        max_403_retries = 2
        
        for attempt in range(1, max_retries + 2):
            try:
                r = self.session.post(
                    url, 
                    json=data, 
                    headers=self._merged_headers(self.API_POST_HEADERS), 
                    timeout=30
                )
                
                if r.status_code >= 400:
                    if r.status_code == 403:
                        retry_403_count += 1
                        if retry_403_count > max_403_retries:
                            logger.error(f"API调用失败 [{endpoint}]: 403错误超过最大重试次数")
                            return None
                        
                        try:
                            rr = self.session.get(
                                f"{self.GRADING_URL}?modelId=68399",
                                headers=self._merged_headers(self.GET_WARMUP_HEADERS),
                                timeout=30,
                                allow_redirects=True,
                            )
                            logger.warning(f"预热重试 {retry_403_count}/{max_403_retries}: HTTP {rr.status_code}")
                        except Exception as e:
                            logger.warning(f"预热重试异常: {e}")
                        time.sleep(1.0)
                        continue
                    
                    logger.error(f"API调用失败 [{endpoint}]: HTTP {r.status_code}")
                    return None
                
                return r.json()
            except Exception as e:
                last_err = e
                logger.warning(f"API调用异常 [{endpoint}] attempt={attempt}: {e}")
                time.sleep(1.0)
        
        if last_err:
            logger.error(f"API最终失败: {last_err}")
        return None
    
    def extract_storage_from_text(self, text: str) -> str:
        """从文本中提取存储容量"""
        match = re.search(r"(\d+\s*(?:GB|TB)(?:\s*\(.*?\))?)", text or "", re.I)
        if match:
            return match.group(1).strip()
        return (text or "").strip()
    
    def create_session(self):
        """创建会话并预热"""
        session = cffi_requests.Session(impersonate="chrome120")
        session.headers.update(self.HEADERS)
        
        if self.proxy_http or self.proxy_https:
            proxies = {}
            if self.proxy_http:
                proxies["http"] = self.proxy_http
            if self.proxy_https:
                proxies["https"] = self.proxy_https
            session.proxies = proxies
            logger.info(f"已配置代理: HTTP={self.proxy_http or 'None'}, HTTPS={self.proxy_https or 'None'}")
        
        warm_urls = [f"{self.GRADING_URL}?modelId=68399", self.BASE_URL]
        for u in warm_urls:
            try:
                r = session.get(u, headers=self._merged_headers(self.GET_WARMUP_HEADERS), timeout=30, allow_redirects=True)
                if r.status_code < 400:
                    break
            except Exception as e:
                logger.warning(f"预热异常: {e}")
        
        return session
    
    def parse_brands_from_content(self, content: str) -> List[dict]:
        """从HTML内容解析品牌列表"""
        if not content:
            return []
        soup = BeautifulSoup(content, "html.parser")
        out = []
        
        for btn in soup.select("[data-type='manufacturer'][data-value]"):
            name_elem = btn.select_one(".card__title")
            name = name_elem.get_text(strip=True) if name_elem else btn.get_text(strip=True)
            value = btn.get("data-value", "")
            try:
                if name and value and str(value).isdigit():
                    out.append({"name": name, "value": int(value)})
            except Exception:
                continue
        
        for opt in soup.select("select option[value]"):
            value = (opt.get("value") or "").strip()
            name = (opt.get_text(strip=True) or "").strip()
            if name and value.isdigit():
                out.append({"name": name, "value": int(value)})
        
        return out
    
    def _dedupe_brands(self, brands: List[dict]) -> List[dict]:
        """品牌去重"""
        seen = set()
        out = []
        for b in brands or []:
            try:
                name = (b.get("name") or "").strip()
                value = int(b.get("value"))
                if not name or value <= 0 or value in seen:
                    continue
                seen.add(value)
                out.append({"name": name, "value": value})
            except Exception:
                continue
        return out
    
    def get_brands(self) -> List[dict]:
        """获取品牌列表"""
        data = {"step": "manufacturers", "group": self.GROUP_SMARTPHONES}
        result = self.api_post("step-search", data)
        if not result:
            return []
        
        brands: List[dict] = []
        
        for key in ("manufacturers", "Manufacturers", "manufacturer", "Manufacturer"):
            arr = result.get(key)
            if isinstance(arr, list) and arr:
                for it in arr:
                    if not isinstance(it, dict):
                        continue
                    name = it.get("name") or it.get("Name") or it.get("ManufacturerName") or it.get("title") or ""
                    value = it.get("value") or it.get("Value") or it.get("ManufacturerId") or it.get("id") or it.get("Id")
                    try:
                        if name and value is not None and str(value).isdigit():
                            brands.append({"name": str(name).strip(), "value": int(value)})
                    except Exception:
                        continue
        
        content = result.get("content") or ""
        if content:
            brands.extend(self.parse_brands_from_content(content))
        
        return self._dedupe_brands(brands)
    
    def search_manufacturers_by_name(self, brand_name: str) -> List[dict]:
        """通过搜索接口查找品牌"""
        logger.info(f"尝试通过搜索接口获取品牌: {brand_name}")
        
        keys = ["q", "search", "term", "keyword", "manufacturer", "manufacturerName", "name"]
        for k in keys:
            data = {"step": "manufacturers", "group": self.GROUP_SMARTPHONES, k: brand_name}
            result = self.api_post("step-search", data)
            if not result:
                continue
            
            content = result.get("content") or ""
            brands = self.parse_brands_from_content(content)
            if brands:
                logger.info(f"从 content 解析到 {len(brands)} 个品牌")
                return self._dedupe_brands(brands)
            
            for key in ("manufacturers", "Manufacturers"):
                arr = result.get(key)
                if isinstance(arr, list) and arr:
                    logger.info(f"从 {key} 字段获取到 {len(arr)} 个品牌")
                    return self._dedupe_brands(arr)
        
        logger.warning(f"搜索接口未能找到品牌: {brand_name}")
        return []
    
    def resolve_brand_id(self, target_brand: str, manufacturers: List[dict]) -> Optional[int]:
        """解析品牌ID"""
        target_norm = self._normalize_brand_name(target_brand)
        
        for m in manufacturers:
            if self._normalize_brand_name(m.get("name", "")) == target_norm:
                return int(m["value"])
        
        for m in manufacturers:
            name_norm = self._normalize_brand_name(m.get("name", ""))
            if target_norm and target_norm in name_norm:
                try:
                    return int(m["value"])
                except Exception:
                    pass
        
        searched = self.search_manufacturers_by_name(target_brand)
        if searched:
            for m in searched:
                name_norm = self._normalize_brand_name(m.get("name", ""))
                if target_norm == name_norm or target_norm in name_norm:
                    try:
                        return int(m["value"])
                    except Exception:
                        pass
        
        if self.brand_overrides.get(target_norm):
            return int(self.brand_overrides[target_norm])
        
        return None
    
    
    def search_models_by_keyword(self, manufacturer_id: int, keyword: str) -> List[dict]:
        """通过搜索关键词获取型号"""
        search_params = [
            {"q": keyword, "manufacturer": manufacturer_id, "step": "items", "group": self.GROUP_SMARTPHONES},
            {"search": keyword, "manufacturer": manufacturer_id, "step": "items", "group": self.GROUP_SMARTPHONES},
            {"term": keyword, "manufacturer": manufacturer_id, "step": "items", "group": self.GROUP_SMARTPHONES},
            {"keyword": keyword, "manufacturer": manufacturer_id, "step": "items", "group": self.GROUP_SMARTPHONES},
            {"model": keyword, "manufacturer": manufacturer_id, "step": "items", "group": self.GROUP_SMARTPHONES},
        ]
        
        for params in search_params:
            result = self.api_post("step-search", params)
            if not result:
                continue
            
            models_data = result.get("models", []) or result.get("Models", []) or result.get("items", []) or result.get("Items", [])
            if models_data and isinstance(models_data, list):
                logger.info(f"搜索关键词 '{keyword}' 找到 {len(models_data)} 个型号")
                return models_data
        
        return []
    
    def get_common_search_keywords(self, brand_name: str) -> List[str]:
        """生成常用搜索关键词"""
        keywords = []
        brand_lower = brand_name.lower()
        
        if "samsung" in brand_lower:
            # 主系列 + 子系列（FE/Plus/Ultra）+ 网络标识（5G）
            keywords.extend([
                "S20", "S20 FE", "S20 FE 5G", "S20 Plus", "S20 Ultra",
                "S21", "S21 FE", "S21 Plus", "S21 Ultra",
                "S22", "S22 Plus", "S22 Ultra",
                "S23", "S23 FE", "S23 Plus", "S23 Ultra",
                "S24", "S24 Plus", "S24 Ultra",
                "Note", "Note20", "Note20 Ultra",
                "A", "A15", "A32", "A52", "A53", "A54", "A55", "A72",
                "M", "Z Flip", "Z Fold"
            ])
        elif "apple" in brand_lower or "iphone" in brand_lower:
            keywords.extend(["iPhone 11", "iPhone 12", "iPhone 13", "iPhone 14", "iPhone 15", "iPhone 16", 
                            "iPhone SE", "iPhone X", "iPhone 7", "iPhone 8"])
        elif "xiaomi" in brand_lower:
            keywords.extend(["Mi", "Redmi", "Poco", "12", "13", "14"])
        elif "oppo" in brand_lower:
            keywords.extend(["Find", "Reno", "A"])
        elif "oneplus" in brand_lower:
            keywords.extend(["Nord", "10", "11", "12"])
        elif "google" in brand_lower:
            keywords.extend(["Pixel 6", "Pixel 7", "Pixel 8", "Pixel 9"])
        elif "motorola" in brand_lower:
            keywords.extend(["Edge", "Moto G", "Razr"])
        elif "realme" in brand_lower:
            keywords.extend(["GT", "C", "9", "11"])
        elif "honor" in brand_lower:
            keywords.extend(["Magic", "50", "60", "70", "80", "90", "200"])
        elif "vivo" in brand_lower:
            keywords.extend(["V", "X", "Y"])
        elif "asus" in brand_lower:
            keywords.extend(["ROG", "Zenfone"])
        
        return keywords
    
    def get_models(self, manufacturer_id: int, brand_name: str = "") -> List[dict]:
        """获取指定品牌的所有型号和容量"""
        data = {
            "step": "items",
            "group": self.GROUP_SMARTPHONES,
            "manufacturer": manufacturer_id,
        }
        result = self.api_post("step-search", data)
        if not result:
            logger.warning(f"manufacturer_id={manufacturer_id} API 返回空结果")
            return []
        
        logger.info(f"manufacturer_id={manufacturer_id} API 返回字段: {list(result.keys())}")
        
        models_data = result.get("models", []) or []
        if not models_data:
            for key in ["Models", "items", "Items", "products", "Products"]:
                alt_data = result.get(key)
                if alt_data and isinstance(alt_data, list):
                    logger.info(f"在 {key} 字段找到数据，共 {len(alt_data)} 项")
                    models_data = alt_data
                    break
        
        logger.info(f"manufacturer_id={manufacturer_id} 下拉列表数据包含 {len(models_data)} 个型号")
        
        base_model_names = set()
        for m in models_data:
            if isinstance(m, dict):
                name = m.get("ItemName", "") or ""
                if name:
                    # 保留5G/4G等网络标识，只去除存储容量
                    base_name = re.sub(r'\s*\d+\s*(?:GB|TB)(?:\s*\([^)]+\))?\s*$', '', name, flags=re.I).strip()
                    if base_name:
                        base_model_names.add(base_name)
                        
                        # 额外提取去除5G/4G后的基础名（用于兜底搜索）
                        base_name_no_network = re.sub(r'\s*(?:5G|4G|LTE)\s*', ' ', base_name, flags=re.I).strip()
                        base_name_no_network = re.sub(r'\s+', ' ', base_name_no_network)
                        if base_name_no_network != base_name:
                            base_model_names.add(base_name_no_network)
        
        if brand_name:
            common_keywords = self.get_common_search_keywords(brand_name)
            logger.info(f"{brand_name} 添加通用搜索关键词: {len(common_keywords)} 个")
            base_model_names.update(common_keywords)
        
        search_models_data = []
        same_result_streak = 0
        base_ids = {
            (m.get("ItemId", "") or m.get("Id", ""))
            for m in models_data
            if isinstance(m, dict) and (m.get("ItemId", "") or m.get("Id", ""))
        }
        for base_name in base_model_names:
            logger.info(f"搜索型号变体: {base_name}")
            searched = self.search_models_by_keyword(manufacturer_id, base_name)
            if searched:
                search_models_data.extend(searched)
                searched_ids = {
                    (m.get("ItemId", "") or m.get("Id", ""))
                    for m in searched
                    if isinstance(m, dict) and (m.get("ItemId", "") or m.get("Id", ""))
                }
                if searched_ids and searched_ids == base_ids:
                    same_result_streak += 1
                else:
                    same_result_streak = 0

                if same_result_streak >= 5:
                    logger.info(f"关键词搜索连续 {same_result_streak} 次返回相同结果，提前结束当前品牌搜索")
                    break
            time.sleep(self.search_delay_seconds)
        
        seen_ids = set()
        merged_data = []
        
        for m in models_data + search_models_data:
            if not isinstance(m, dict):
                continue
            item_id = m.get("ItemId", "") or m.get("Id", "")
            if item_id and item_id not in seen_ids:
                seen_ids.add(item_id)
                merged_data.append(m)
            elif not item_id:
                merged_data.append(m)
        
        logger.info(f"manufacturer_id={manufacturer_id} 合并后共 {len(merged_data)} 个型号（下拉: {len(models_data)}, 搜索: {len(search_models_data)}）")
        
        models: List[dict] = []
        total_subitems = 0
        
        for m in merged_data:
            if not isinstance(m, dict):
                continue
            model_info = {
                "name": m.get("ItemName", "") or "",
                "id": m.get("ItemId", "") or "",
                "price": m.get("Price"),
                "currency": m.get("CurrencySymbol", "€"),
                "subitems": [],
            }
            
            subitems_data = m.get("SubItems", []) or []
            for sub in subitems_data:
                if not isinstance(sub, dict):
                    continue
                model_info["subitems"].append({
                    "id": sub.get("Id", "") or "",
                    "name": sub.get("ProductName", "") or "",
                    "price": sub.get("Price"),
                })
                total_subitems += 1
            
            models.append(model_info)
        
        logger.info(f"manufacturer_id={manufacturer_id} 解析完成: {len(models)} 个型号, {total_subitems} 个子项")
        return models
    
    def scrape_brand(self, brand_name: str, manufacturer_id: int):
        """抓取指定品牌的数据"""
        models = self.get_models(manufacturer_id, brand_name)
        logger.info(f"{brand_name}: 找到 {len(models)} 个型号")
        
        brand_count = 0
        skip_count = 0
        no_price_count = 0
        
        for model in models:
            model_name = model.get("name") or ""
            subitems = model.get("subitems") or []
            
            model_name_parts = model_name.split()
            if len(model_name_parts) >= 4:
                mid = len(model_name_parts) // 2
                first_half = " ".join(model_name_parts[:mid])
                second_half = " ".join(model_name_parts[mid:])
                if first_half.lower() == second_half.lower():
                    model_name = first_half
            
            if subitems:
                for sub in subitems:
                    storage = self.extract_storage_from_text(sub.get("name", ""))
                    price = sub.get("price")
                    price_str = str(price) if price is not None else ""
                    
                    if price is None:
                        no_price_count += 1
                    
                    foxway_sku = self.build_foxway_sku(brand_name, model_name, storage)
                    if foxway_sku in self.done_keys:
                        skip_count += 1
                        continue
                    
                    sku_clean = foxway_sku.replace(" ", "").lower()
                    record = {
                        "Foxway SKU": foxway_sku,
                        "Foxway Price (Grade A)": price_str,
                        "SKU Clean (Internal)": sku_clean,
                        "Mapping SKU (Message)": "",
                        "SKU Clean (Mapped)": "",
                        "Reference Price (Foxway)": "",
                    }
                    self.append_record_to_csv(record)
                    self.done_keys.add(foxway_sku)
                    brand_count += 1
            else:
                storage = ""
                m = re.search(r"(\d+\s*(?:GB|TB))", model_name or "", re.I)
                if m:
                    storage = m.group(1).strip()
                
                price = model.get("price")
                price_str = str(price) if price is not None else ""
                
                if price is None:
                    no_price_count += 1
                
                foxway_sku = self.build_foxway_sku(brand_name, model_name, storage)
                if foxway_sku in self.done_keys:
                    skip_count += 1
                    continue
                
                sku_clean = foxway_sku.replace(" ", "").lower()
                record = {
                    "Foxway SKU": foxway_sku,
                    "Foxway Price (Grade A)": price_str,
                    "SKU Clean (Internal)": sku_clean,
                    "Mapping SKU (Message)": "",
                    "SKU Clean (Mapped)": "",
                    "Reference Price (Foxway)": "",
                }
                self.append_record_to_csv(record)
                self.done_keys.add(foxway_sku)
                brand_count += 1
        
        self.flush_buffer()
        logger.info(f"{brand_name}: 新增 {brand_count} 条 | 跳过 {skip_count} 条 | 无价格 {no_price_count} 条")
        return brand_count, skip_count
    
    def run(self, target_brands: Union[List[str], str] = "all"):
        """
        运行爬虫
        
        Args:
            target_brands: 目标品牌列表，"all" 表示抓取所有品牌，或传入品牌列表如 ["Samsung", "Apple"]
        """
        if target_brands == "all":
            brands_to_scrape = self.ALL_BRANDS.copy()
        elif isinstance(target_brands, str):
            brands_to_scrape = [target_brands]
        else:
            brands_to_scrape = target_brands
        
        seen_norm = set()
        final_brands: List[str] = []
        for b in brands_to_scrape:
            nb = self._normalize_brand_name(b)
            if nb in seen_norm:
                continue
            seen_norm.add(nb)
            final_brands.append(b)
        
        logger.info("=" * 60)
        logger.info("MediaMarkt 手机价格爬虫（类结构版）")
        logger.info(f"输出 CSV: {self.output_csv}")
        logger.info(f"目标品牌: {', '.join(final_brands)}")
        logger.info("=" * 60)
        
        self.reset_current_task()
        self.brand_overrides = self.load_brand_overrides()
        self.session = self.create_session()
        
        try:
            test_response = self.session.get(
                self.BASE_URL,
                headers=self._merged_headers(self.GET_WARMUP_HEADERS),
                timeout=15,
                allow_redirects=True
            )
            if test_response.status_code == 403:
                logger.error("网站返回403禁止访问，请检查代理配置")
                return
        except Exception as e:
            error_msg = str(e)
            if "Could not resolve host" in error_msg or "DNS" in error_msg:
                logger.error(f"DNS解析失败: {error_msg}")
                logger.error("请检查网络连接或VPN配置")
                return
            else:
                logger.warning(f"网络连接测试失败: {e}")
        
        logger.info("获取品牌列表...")
        manufacturers = self.get_brands()
        logger.info(f"找到 {len(manufacturers)} 个品牌")
        
        if not manufacturers:
            logger.warning("manufacturers 接口返回空")
        
        total_new = 0
        total_skip = 0
        
        for idx, brand in enumerate(final_brands, 1):
            logger.info(f"[{idx}/{len(final_brands)}] 品牌: {brand}")
            manufacturer_id = self.resolve_brand_id(brand, manufacturers)
            
            if not manufacturer_id:
                logger.warning(f"未找到该品牌的 manufacturer id：{brand}")
                continue
            
            time.sleep(0.5)
            c_new, c_skip = self.scrape_brand(brand, manufacturer_id)
            total_new += c_new
            total_skip += c_skip
        
        self.flush_buffer()
        
        logger.info("=" * 60)
        logger.info(f"完成：新增 {total_new} 条 | 跳过 {total_skip} 条 | 本次结果 {len(self.current_records)} 条")
        logger.info("=" * 60)
        
        self.convert_csv_to_xlsx()

    # 按照sku文档的顺序抓取方便排查
    def parse_sku_file(self, sku_file_path: str) -> List[Dict[str, str]]:
        """解析SKU文件，返回SKU列表
        
        Returns:
            List of dict with keys: brand, model, storage, full_sku
        """
        sku_list = []
        
        try:
            with open(sku_file_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line or line == "Mapping SKU (Message)":
                        continue
                    
                    # 格式: Brand Model|Storage
                    if '|' in line:
                        parts = line.split('|')
                        if len(parts) == 2:
                            model_part = parts[0].strip()
                            storage_part = parts[1].strip()
                            
                            # 提取品牌（第一个单词）
                            brand = model_part.split()[0] if model_part else ""
                            
                            sku_list.append({
                                'brand': brand,
                                'model': model_part,
                                'storage': storage_part,
                                'full_sku': f"{model_part} {storage_part}"
                            })
            
            logger.info(f"从 {sku_file_path} 加载了 {len(sku_list)} 个SKU")
        except Exception as e:
            logger.error(f"解析SKU文件失败: {e}")
        
        return sku_list
    
    def search_specific_sku(self, manufacturer_id: int, brand: str, model: str, storage: str) -> Optional[Dict]:
        """精确搜索指定的SKU
        
        Args:
            manufacturer_id: 品牌ID
            brand: 品牌名
            model: 型号名（含品牌）
            storage: 存储容量
        
        Returns:
            包含价格信息的字典，如果未找到返回None
        """
        # 去除品牌前缀，获取纯型号名
        model_without_brand = model.replace(brand, "", 1).strip()
        
        # 构建多个搜索关键词
        search_keywords = [
            model,  # 完整型号
            model_without_brand,  # 去除品牌的型号
            f"{model_without_brand} {storage}",  # 型号+存储
        ]
        
        # 尝试每个关键词
        for keyword in search_keywords:
            searched = self.search_models_by_keyword(manufacturer_id, keyword)
            if searched:
                # 在结果中查找匹配的存储容量
                for item in searched:
                    if not isinstance(item, dict):
                        continue
                    
                    item_name = item.get("ItemName", "") or ""
                    subitems = item.get("SubItems", []) or []
                    
                    # 检查主项目
                    if storage in item_name:
                        return {
                            'name': item_name,
                            'price': item.get("Price"),
                            'storage': storage,
                            'source': 'main_item'
                        }
                    
                    # 检查子项目
                    for sub in subitems:
                        if not isinstance(sub, dict):
                            continue
                        sub_name = sub.get("ProductName", "") or ""
                        if storage in sub_name:
                            return {
                                'name': item_name,
                                'sub_name': sub_name,
                                'price': sub.get("Price"),
                                'storage': storage,
                                'source': 'sub_item'
                            }
        
        return None
    
    
    def run_by_sku_list(self, sku_file_path: str):
        """
        按照SKU文件中的顺序抓取数据
        
        Args:
            sku_file_path: SKU列表文件路径
        """
        logger.info("="* 60)
        logger.info("MediaMarkt 手机价格爬虫（按SKU列表顺序抓取）")
        logger.info(f"输出 CSV: {self.output_csv}")
        logger.info(f"SKU文件: {sku_file_path}")
        logger.info("="* 60)
        
        # 解析SKU文件
        sku_list = self.parse_sku_file(sku_file_path)
        if not sku_list:
            logger.error("SKU文件为空或解析失败")
            return
        
        # 初始化
        self.reset_current_task()
        self.brand_overrides = self.load_brand_overrides()
        self.session = self.create_session()
        
        # 网络测试
        try:
            test_response = self.session.get(
                self.BASE_URL,
                headers=self._merged_headers(self.GET_WARMUP_HEADERS),
                timeout=15,
                allow_redirects=True
            )
            if test_response.status_code == 403:
                logger.error("网站返回403禁止访问，请检查代理配置")
                return
        except Exception as e:
            logger.warning(f"网络连接测试失败: {e}")
        
        # 获取品牌列表
        logger.info("获取品牌列表...")
        manufacturers = self.get_brands()
        logger.info(f"找到 {len(manufacturers)} 个品牌")
        
        # 按品牌分组SKU
        from collections import defaultdict
        skus_by_brand = defaultdict(list)
        for sku in sku_list:
            skus_by_brand[sku['brand']].append(sku)
        
        # 统计
        total_processed = 0
        total_found = 0
        total_missing = 0
        total_skipped = 0
        
        # 按品牌处理
        for brand, brand_skus in skus_by_brand.items():
            logger.info(f"\n处理品牌: {brand} ({len(brand_skus)} 个SKU)")
            
            # 解析品牌ID
            manufacturer_id = self.resolve_brand_id(brand, manufacturers)
            if not manufacturer_id:
                logger.warning(f"未找到品牌 {brand} 的ID，跳过 {len(brand_skus)} 个SKU")
                total_missing += len(brand_skus)
                continue
            
            # 逐个处理该品牌的SKU
            for idx, sku_info in enumerate(brand_skus, 1):
                total_processed += 1
                model = sku_info['model']
                storage = sku_info['storage']
                full_sku = sku_info['full_sku']
                
                logger.info(f"  [{idx}/{len(brand_skus)}] 搜索: {full_sku}")
                
                # 检查是否已存在
                foxway_sku = self.build_foxway_sku(brand, model, storage)
                if foxway_sku in self.done_keys:
                    logger.info(f"    ✓ 已存在，跳过")
                    total_skipped += 1
                    continue
                
                # 搜索该SKU
                result = self.search_specific_sku(manufacturer_id, brand, model, storage)
                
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
                    
                    self.append_record_to_csv(record)
                    self.done_keys.add(foxway_sku)
                    total_found += 1
                    logger.info(f"找到价格: {price_str}")
                else:
                    logger.warning(f"未找到")
                    total_missing += 1
                
                # 延迟避免请求过快
                time.sleep(0.2)
        
        # 输出统计
        logger.info("\n" + "="* 60)
        logger.info("抓取完成统计")
        logger.info(f"总SKU数: {len(sku_list)}")
        logger.info(f"已处理: {total_processed}")
        logger.info(f"找到: {total_found}")
        logger.info(f"跳过（已存在）: {total_skipped}")
        logger.info(f"未找到: {total_missing}")
        logger.info(f"成功率: {total_found / total_processed * 100:.1f}%" if total_processed > 0 else "N/A")
        logger.info("="* 60)
        
        self.convert_csv_to_xlsx()


def main():
    """主函数 - 示例用法"""
    scraper = MobileSearch()
    
    # 方式1: 抓取所有品牌
    # scraper.run("all")
    
    # 方式2: 抓取指定品牌
    
    scraper.run(["Apple", "Samsung"])
    
    # 方式3: 抓取单个品牌
    # scraper.run("Samsung")

    # 按照sku文档顺序抓取
    # scraper.run_by_sku_list("md/sku.md")


if __name__ == "__main__":
    main()
