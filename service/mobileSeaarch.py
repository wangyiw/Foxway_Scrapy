"""
MediaMarkt 手机价格爬虫（API版）

要求：
1) 必须通过后端 wp-json API 获取数据（不直接从前端页面解析机型/价格）
2) 写入 CSV，列名与模板一致，并把 “型号 + 存储” 合并到一个单元格（Foxway SKU）
3) 通过代理访问目标站点并调用后端 API 获取数据
"""

from __future__ import annotations

from curl_cffi import requests as cffi_requests
import csv
import json
import os
import re
import time
from typing import Dict, List, Optional, Set

from bs4 import BeautifulSoup
from openpyxl import Workbook
import logging
    
logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

base_url = "https://vendermovil.mediamarkt.es/standard-trade-in/"
GRADING_URL = "https://vendermovil.mediamarkt.es/trade-in-grading/"
API_BASE = "https://vendermovil.mediamarkt.es/wp-json/api/v1/"

GROUP_SMARTPHONES = 1

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

OUTPUT_CSV = os.path.join(SCRIPT_DIR, "mobile_prices_out.csv")
OUTPUT_XLSX = os.path.join(SCRIPT_DIR, "mobile_prices_out.xlsx")


CSV_COLUMNS = [
    "Foxway SKU",
    "Foxway Price (Grade A)",
    "SKU Clean (Internal)",
    "Mapping SKU (Message)",
    "SKU Clean (Mapped)",
    "Reference Price (Foxway)",
]

BRAND_OVERRIDES_FILE = os.path.join(SCRIPT_DIR, "brand_overrides.json")

# 代理配置（支持VPN环境）
# 格式: "http://127.0.0.1:7890" 或 "socks5://127.0.0.1:1080"
PROXY_HTTP = os.getenv("HTTP_PROXY", "").strip()
PROXY_HTTPS = os.getenv("HTTPS_PROXY", "").strip()

LEGACY_BRAND_OVERRIDES_FILE = os.path.join(
    SCRIPT_DIR, "..", "scripy", "api", "brand_overrides.json"
)

DESIRED_BRANDS = [
    "Apple",
    "Samsung",
    "Oneplus",
    "Google",
    "OPPO",
    "Xiaomi",
    "Motorola",
    "Asus",
    "Realme",
    "ZTE",
    "vivo",
    "TCL",
    "Honor",
]


HEADERS = {
    "Content-Language": "es",
    "Referer": base_url,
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


class mobileSearch():
    def xxx():

    
def _normalize_brand_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip()).lower()


def _merged_headers(session, extra: dict) -> dict:
    base = {}
    try:
        base.update(getattr(session, "headers", {}) or {})
    except Exception:
        pass
    if extra:
        base.update(extra)
    return base


def load_brand_overrides() -> Dict[str, int]:
    candidate_files = [BRAND_OVERRIDES_FILE]
    if os.path.exists(LEGACY_BRAND_OVERRIDES_FILE):
        candidate_files.append(LEGACY_BRAND_OVERRIDES_FILE)

    override_path = next((p for p in candidate_files if os.path.exists(p)), None)
    if not override_path:
        return {}

    try:
        with open(override_path, "r", encoding="utf-8") as f:
            data = json.load(f) or {}

        # 统一key（忽略大小写/空白）
        out: Dict[str, int] = {}
        for k, v in data.items():
            if v is None:
                continue
            sv = str(v).strip()
            if sv.isdigit():
                out[_normalize_brand_name(k)] = int(sv)
        return out
    except Exception as e:
        logger.error(f"读取品牌补齐配置失败: {e}")
        return {}


def build_foxway_sku(brand: str, model: str, storage: str) -> str:
    """
    构建 Foxway SKU 格式：
    - model 已经在 scrape_brand 中清理过重复
    - 移除 model 末尾的存储信息
    - 追加标准化的 storage
    - 只在 model 中不包含 brand 时才添加 brand 前缀
    """
    brand = (brand or "").strip()
    model = (model or "").strip()
    storage = (storage or "").strip()

    # 如果 model 为空，直接返回 brand
    if not model:
        return brand
    
    # 移除 model 末尾的存储容量信息（如果存在）
    # 例如: "iPhone 17e 512GB" -> "iPhone 17e"
    model_clean = re.sub(r'\s*\d+\s*(?:GB|TB)(?:\s*\([^)]+\))?\s*$', '', model, flags=re.I).strip()
    
    # 如果 model 中不包含 brand，则添加 brand 前缀
    model_norm = _normalize_brand_name(model_clean)
    brand_norm = _normalize_brand_name(brand)
    
    if brand and brand_norm not in model_norm:
        sku = f"{brand} {model_clean}".strip()
    else:
        sku = model_clean
    
    # 追加存储容量
    if storage:
        sku = f"{sku} {storage}".strip()
    
    # 清理多余空格
    sku = re.sub(r"\s+", " ", sku).strip()
    return sku


def load_existing_records() -> Set[str]:
    """断点续爬：只有当 Foxway SKU 且价格不为空时才算已完成"""
    done: Set[str] = set()
    if not os.path.exists(OUTPUT_CSV):
        return done

    try:
        with open(OUTPUT_CSV, "r", encoding="utf-8-sig") as f:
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


def append_record_to_csv(record: Dict[str, str]) -> None:
    file_exists = os.path.exists(OUTPUT_CSV)
    try:
        with open(OUTPUT_CSV, "a", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            if not file_exists:
                writer.writeheader()
            writer.writerow({k: record.get(k, "") for k in CSV_COLUMNS})
    except Exception as e:
        logger.error(f"保存记录失败: {e}")


def convert_csv_to_xlsx(csv_path: str, xlsx_path: str) -> None:
    """
    转换csv文件为xlsx表格形式
    """
    if not os.path.exists(csv_path):
        logger.warning(f"未找到CSV文件，跳过XLSX转换: {csv_path}")
        return

    try:
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "mobile_prices"

        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            for row in reader:
                worksheet.append(row)

        workbook.save(xlsx_path)
        logger.info(f"已生成 XLSX: {xlsx_path}")
    except Exception as e:
        logger.error(f"CSV转换XLSX失败: {e}")


def api_post(session, endpoint: str, data: dict, max_retries: int = 2):
    """
    调用后端 API（POST）,后端api调用方式抓取数据
    403 时通过预热页面重试；仍失败则返回 None
    """
    url = API_BASE + endpoint
    last_err = None
    retry_403_count = 0
    max_403_retries = 2

    for attempt in range(1, max_retries + 2):
        try:
            r = session.post(url, json=data, headers=_merged_headers(session, API_POST_HEADERS), timeout=30)
            if r.status_code >= 400:
                if r.status_code == 403:
                    retry_403_count += 1
                    if retry_403_count > max_403_retries:
                        logger.error(f"API调用失败 [{endpoint}]: 403错误超过最大重试次数({max_403_retries})")
                        return None
                    
                    try:
                        # 先尝试用 warmup 触发页面预热后重试
                        rr = session.get(
                            f"{GRADING_URL}?modelId=68399",
                            headers=_merged_headers(session, GET_WARMUP_HEADERS),
                            timeout=30,
                            allow_redirects=True,
                        )
                        logger.warning(
                            f"预热重试 {retry_403_count}/{max_403_retries}: HTTP {rr.status_code} ct={rr.headers.get('content-type','')}"
                        )
                    except Exception as e:
                        logger.warning(f"预热重试异常: {e}")
                    time.sleep(1.0)
                    continue

                logger.error(f"API调用失败 [{endpoint}]: HTTP {r.status_code} ct={r.headers.get('content-type','')}")
                snippet = (r.text or "").strip().replace("\n", " ")
                if snippet:
                    logger.error(f"响应片段: {snippet[:220]}")
                return None

            return r.json()
        except Exception as e:
            last_err = e
            logger.warning(f"API调用异常 [{endpoint}] attempt={attempt}: {e}")
            time.sleep(1.0)

    if last_err:
        logger.error(f"API最终失败: {last_err}")
    return None


def extract_storage_from_text(text: str) -> str:
    match = re.search(r"(\d+\s*(?:GB|TB)(?:\s*\(.*?\))?)", text or "", re.I)
    if match:
        return match.group(1).strip()
    return (text or "").strip()


def create_session():
    """
    创建 curl_cffi session，并按环境变量配置代理。
    """
    session = cffi_requests.Session(impersonate="chrome120")
    session.headers.update(HEADERS)
    
    # 配置代理（如果设置了环境变量）
    if PROXY_HTTP or PROXY_HTTPS:
        proxies = {}
        if PROXY_HTTP:
            proxies["http"] = PROXY_HTTP
        if PROXY_HTTPS:
            proxies["https"] = PROXY_HTTPS
        session.proxies = proxies
        logger.info(f"已配置代理: HTTP={PROXY_HTTP or 'None'}, HTTPS={PROXY_HTTPS or 'None'}")

    # 预热
    warm_urls = [f"{GRADING_URL}?modelId=68399", base_url]
    warm_ok = False
    last_status = None
    for u in warm_urls:
        try:
            r = session.get(u, headers=_merged_headers(session, GET_WARMUP_HEADERS), timeout=30, allow_redirects=True)
            last_status = r.status_code
            if r.status_code < 400:
                warm_ok = True
                break
        except Exception as e:
            error_msg = str(e)
            if "Could not resolve host" in error_msg or "DNS" in error_msg:
                logger.error(f"预热失败: DNS解析错误，请检查网络连接 - {error_msg}")
            else:
                logger.warning(f"预热异常: {e} url={u}")

    return session


def parse_brands_from_content(content: str) -> List[dict]:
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
    # option 兜底
    for opt in soup.select("select option[value]"):
        value = (opt.get("value") or "").strip()
        name = (opt.get_text(strip=True) or "").strip()
        if name and value.isdigit():
            out.append({"name": name, "value": int(value)})
    return out


def _dedupe_brands(brands: List[dict]) -> List[dict]:
    seen = set()
    out = []
    for b in brands or []:
        try:
            name = (b.get("name") or "").strip()
            value = int(b.get("value"))
            if not name or value <= 0:
                continue
            if value in seen:
                continue
            seen.add(value)
            out.append({"name": name, "value": value})
        except Exception:
            continue
    return out


def get_brands(session) -> List[dict]:
    """获取 manufacturers 列表（有按钮/有下拉/有 JSON直出则能拿到）"""
    data = {"step": "manufacturers", "group": GROUP_SMARTPHONES}
    result = api_post(session, "step-search", data)
    if not result:
        return []

    brands: List[dict] = []

    # JSON直出兜底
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

    # HTML内容解析
    content = result.get("content") or ""
    if content:
        brands.extend(parse_brands_from_content(content))

    return _dedupe_brands(brands)


def search_manufacturers_by_name(session, brand_name: str) -> List[dict]:
    """
    用“输入框搜索”的思路做 API 搜索兜底（不从前端抓数据，只调用API）。
    如果此接口不支持这些参数，会返回空列表。
    """
    logger.info(f"尝试通过搜索接口获取品牌: {brand_name}")
    
    # 尝试常见参数名
    keys = ["q", "search", "term", "keyword", "manufacturer", "manufacturerName", "name"]
    for k in keys:
        data = {"step": "manufacturers", "group": GROUP_SMARTPHONES, k: brand_name}
        result = api_post(session, "step-search", data)
        if not result:
            continue

        logger.info(f"搜索参数 {k}={brand_name} 返回结果键: {list(result.keys())}")

        content = result.get("content") or ""
        brands = parse_brands_from_content(content)
        if brands:
            logger.info(f"从 content 解析到 {len(brands)} 个品牌: {[b.get('name') for b in brands]}")
            return _dedupe_brands(brands)

        # JSON直出可能也会返回数组
        for key in ("manufacturers", "Manufacturers"):
            arr = result.get(key)
            if isinstance(arr, list) and arr:
                logger.info(f"从 {key} 字段获取到 {len(arr)} 个品牌")
                return _dedupe_brands(arr)

    logger.warning(f"搜索接口未能找到品牌: {brand_name}")
    return []


def resolve_brand_id(session, target_brand: str, manufacturers: List[dict]) -> Optional[int]:
    target_norm = _normalize_brand_name(target_brand)
    for m in manufacturers:
        if _normalize_brand_name(m.get("name", "")) == target_norm:
            return int(m["value"])

    # substring 兜底（比如 "Samsung" vs "Samsung Electronics"）
    for m in manufacturers:
        name_norm = _normalize_brand_name(m.get("name", ""))
        if target_norm and target_norm in name_norm:
            try:
                return int(m["value"])
            except Exception:
                pass

    # 搜索接口兜底（对应 vivo/TCL/Honor 这类输入框逻辑）
    searched = search_manufacturers_by_name(session, target_brand)
    if searched:
        for m in searched:
            name_norm = _normalize_brand_name(m.get("name", ""))
            if target_norm == name_norm or target_norm in name_norm:
                try:
                    return int(m["value"])
                except Exception:
                    pass

    # 最后用 overrides 手工补齐
    overrides = load_brand_overrides()
    if overrides.get(target_norm):
        return int(overrides[target_norm])

    return None


def search_models_by_keyword(session, manufacturer_id: int, keyword: str) -> List[dict]:
    """通过搜索关键词获取型号（模拟搜索框功能）"""
    search_params = [
        {"q": keyword, "manufacturer": manufacturer_id, "step": "items", "group": GROUP_SMARTPHONES},
        {"search": keyword, "manufacturer": manufacturer_id, "step": "items", "group": GROUP_SMARTPHONES},
        {"term": keyword, "manufacturer": manufacturer_id, "step": "items", "group": GROUP_SMARTPHONES},
        {"keyword": keyword, "manufacturer": manufacturer_id, "step": "items", "group": GROUP_SMARTPHONES},
        {"model": keyword, "manufacturer": manufacturer_id, "step": "items", "group": GROUP_SMARTPHONES},
    ]
    
    for params in search_params:
        result = api_post(session, "step-search", params)
        if not result:
            continue
            
        models_data = result.get("models", []) or result.get("Models", []) or result.get("items", []) or result.get("Items", [])
        if models_data and isinstance(models_data, list):
            logger.info(f"搜索关键词 '{keyword}' 找到 {len(models_data)} 个型号（参数: {list(params.keys())[0]}）")
            return models_data
    
    return []


def get_common_search_keywords(brand_name: str) -> List[str]:
    """生成常用搜索关键词，用于发现下拉列表中没有的型号"""
    keywords = []
    brand_lower = brand_name.lower()
    
    # 为不同品牌定义常见型号系列
    if "samsung" in brand_lower:
        # Samsung 常见系列
        keywords.extend(["S20", "S21", "S22", "S23", "S24", "Note", "A", "M", "Z Flip", "Z Fold"])
    elif "apple" in brand_lower or "iphone" in brand_lower:
        # iPhone 系列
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


def get_models(session, manufacturer_id: int, brand_name: str = "") -> List[dict]:
    """获取指定品牌的所有型号和容量（含价格）- 包含下拉列表和搜索结果"""
    data = {
        "step": "items",
        "group": GROUP_SMARTPHONES,
        "manufacturer": manufacturer_id,
    }
    result = api_post(session, "step-search", data)
    if not result:
        logger.warning(f"manufacturer_id={manufacturer_id} API 返回空结果")
        return []

    logger.info(f"manufacturer_id={manufacturer_id} API 返回字段: {list(result.keys())}")
    
    models_data = result.get("models", []) or []
    if not models_data:
        logger.warning(f"manufacturer_id={manufacturer_id} models 字段为空，检查其他可能字段")
        for key in ["Models", "items", "Items", "products", "Products"]:
            alt_data = result.get(key)
            if alt_data and isinstance(alt_data, list):
                logger.info(f"在 {key} 字段找到数据，共 {len(alt_data)} 项")
                models_data = alt_data
                break
    
    logger.info(f"manufacturer_id={manufacturer_id} 下拉列表数据包含 {len(models_data)} 个型号")
    
    # 策略1: 从下拉列表数据中提取基础型号名称
    base_model_names = set()
    for m in models_data:
        if isinstance(m, dict):
            name = m.get("ItemName", "") or ""
            if name:
                base_name = re.sub(r'\s*\d+\s*(?:GB|TB).*$', '', name, flags=re.I).strip()
                if base_name:
                    base_model_names.add(base_name)
    
    # 策略2: 添加通用搜索关键词（不依赖下拉列表）
    if brand_name:
        common_keywords = get_common_search_keywords(brand_name)
        logger.info(f"{brand_name} 添加通用搜索关键词: {len(common_keywords)} 个")
        base_model_names.update(common_keywords)
    
    # 对每个基础型号/关键词进行搜索
    search_models_data = []
    for base_name in base_model_names:
        logger.info(f"搜索型号变体: {base_name}")
        searched = search_models_by_keyword(session, manufacturer_id, base_name)
        if searched:
            search_models_data.extend(searched)
        time.sleep(0.3)  # 避免请求过快
    
    # 合并下拉列表和搜索结果，使用ItemId去重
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
            # 如果没有ID，也添加进去（避免丢失数据）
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
            model_info["subitems"].append(
                {
                    "id": sub.get("Id", "") or "",
                    "name": sub.get("ProductName", "") or "",
                    "price": sub.get("Price"),
                }
            )
            total_subitems += 1

        models.append(model_info)

    logger.info(f"manufacturer_id={manufacturer_id} 解析完成: {len(models)} 个型号, {total_subitems} 个子项（容量变体）")
    return models


def scrape_brand(session, brand_name: str, manufacturer_id: int, done_keys: Set[str]):
    models = get_models(session, manufacturer_id, brand_name)
    logger.info(f"{brand_name}: 找到 {len(models)} 个型号")

    brand_count = 0
    skip_count = 0
    no_price_count = 0
    processed_models = 0

    for model in models:
        model_name = model.get("name") or ""
        subitems = model.get("subitems") or []
        processed_models += 1
        
        # 清理 model_name 中的重复部分
        # 例如: "Apple iPhone 17e Apple iPhone 17e" -> "Apple iPhone 17e"
        model_name_parts = model_name.split()
        if len(model_name_parts) >= 4:
            mid = len(model_name_parts) // 2
            first_half = " ".join(model_name_parts[:mid])
            second_half = " ".join(model_name_parts[mid:])
            if first_half.lower() == second_half.lower():
                model_name = first_half

        if subitems:
            logger.info(f"{brand_name} - {model_name}: {len(subitems)} 个容量变体")
            for sub in subitems:
                storage = extract_storage_from_text(sub.get("name", ""))
                price = sub.get("price")
                price_str = str(price) if price is not None else ""
                
                if price is None:
                    no_price_count += 1
                    logger.warning(f"{brand_name} - {model_name} - {storage}: 无价格数据")

                foxway_sku = build_foxway_sku(brand_name, model_name, storage)
                if foxway_sku in done_keys:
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
                append_record_to_csv(record)
                done_keys.add(foxway_sku)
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
                logger.warning(f"{brand_name} - {model_name}: 无价格数据（无子项）")

            foxway_sku = build_foxway_sku(brand_name, model_name, storage)
            if foxway_sku in done_keys:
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
            append_record_to_csv(record)
            done_keys.add(foxway_sku)
            brand_count += 1

    logger.info(f"{brand_name}: 处理 {processed_models} 个型号 | 新增 {brand_count} 条 | 跳过 {skip_count} 条 | 无价格 {no_price_count} 条")
    return brand_count, skip_count


def main():
    seen_norm = set()
    target_brands: List[str] = []
    for b in DESIRED_BRANDS:
        nb = _normalize_brand_name(b)
        if nb in seen_norm:
            continue
        seen_norm.add(nb)
        target_brands.append(b)

    logger.info("MediaMarkt 手机价格爬虫（service版，API）")
    logger.info(f"输出 CSV: {OUTPUT_CSV}")

    done_keys = load_existing_records()
    session = create_session()

    # 验证session是否可用
    try:
        test_response = session.get(
            base_url,
            headers=_merged_headers(session, GET_WARMUP_HEADERS),
            timeout=15,
            allow_redirects=True
        )
        if test_response.status_code == 403:
            logger.error("网站返回403禁止访问。")
            logger.error("解决方案：")
            logger.error("1. 请检查代理端口是否正确")
            logger.error("2. 请检查VPN或本地代理是否正常工作")
            logger.error("3. 请确认目标站点当前可通过浏览器访问")
            return
    except Exception as e:
        error_msg = str(e)
        if "Could not resolve host" in error_msg or "DNS" in error_msg:
            logger.error("错误：无法连接到目标网站 - DNS解析失败")
            logger.error(f"详细信息: {error_msg}")
            logger.error("请检查：")
            logger.error("1. 网络连接是否正常")
            logger.error("2. 是否需要VPN访问该网站")
            logger.error("3. DNS设置是否正确")
            return
        else:
            logger.warning(f"网络连接测试失败: {e}")
            logger.warning("继续尝试API调用...")

    logger.info("获取品牌列表...")
    manufacturers = get_brands(session)
    logger.info(f"找到 {len(manufacturers)} 个品牌（来自 manufacturers 接口）")

    if not manufacturers:
        logger.warning("manufacturers 接口返回空。")

    total_new = 0
    total_skip = 0

    for idx, brand in enumerate(target_brands, 1):
        logger.info(f"[{idx}/{len(target_brands)}] 品牌: {brand}")
        manufacturer_id = resolve_brand_id(session, brand, manufacturers)

        if not manufacturer_id:
            logger.warning(f"未找到该品牌的 manufacturer id：{brand}（请检查代理连通性或用 brand_overrides.json 补齐）")
            continue

        # 为了降低触发风控概率，品牌之间轻微延迟
        time.sleep(0.5)
        c_new, c_skip = scrape_brand(session, brand, manufacturer_id, done_keys)
        total_new += c_new
        total_skip += c_skip

    logger.info(f"完成：新增 {total_new} 条 | 跳过 {total_skip} 条 | CSV已累计 {len(done_keys)} 条")
    convert_csv_to_xlsx(OUTPUT_CSV, OUTPUT_XLSX)


if __name__ == "__main__":
    main()

