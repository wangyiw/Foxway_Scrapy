"""
MediaMarkt 手机价格爬虫（API版）
不使用Selenium，直接通过curl_cffi调用后端API获取数据
使用Chrome TLS指纹绕过反爬检测
"""
from curl_cffi import requests as cffi_requests
import re
import os
import csv
import time
import json
import pandas as pd
from bs4 import BeautifulSoup

base_url = "https://vendermovil.mediamarkt.es/standard-trade-in/"
GRADING_URL = "https://vendermovil.mediamarkt.es/trade-in-grading/"
API_BASE = "https://vendermovil.mediamarkt.es/wp-json/api/v1/"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_FILE = os.path.join(SCRIPT_DIR, "mobile_prices_api.csv")
XLSX_FILE = os.path.join(SCRIPT_DIR, "mobile_prices_api.xlsx")
BRAND_OVERRIDES_FILE = os.path.join(SCRIPT_DIR, "brand_overrides.json")
SESSION_COOKIES_FILE = os.path.join(SCRIPT_DIR, "session_cookies.json")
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
    "sec-ch-ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
}

API_POST_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json;charset=UTF-8",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "sec-ch-ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
}

def _merged_headers(session, extra: dict) -> dict:
    base = {}
    try:
        base.update(getattr(session, "headers", {}) or {})
    except Exception:
        pass
    if extra:
        base.update(extra)
    return base

# Smartphones分类ID
GROUP_SMARTPHONES = 1

# ============================================================
# 品牌补齐（用于“输入框搜索品牌”，页面无按钮的情况）
# ============================================================
def _normalize_brand_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip()).lower()


def load_brand_overrides():
    """
    可选：从 brand_overrides.json 读取品牌ID映射，用于补齐页面未渲染按钮的品牌。

    文件格式示例：
    {
      "vivo": 123,
      "tcl": 456,
      "honor": 789
    }
    """
    if not os.path.exists(BRAND_OVERRIDES_FILE):
        return {}
    try:
        with open(BRAND_OVERRIDES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f) or {}
        # 统一key（忽略大小写/空白）
        return {_normalize_brand_name(k): int(v) for k, v in data.items() if str(v).isdigit()}
    except Exception as e:
        print(f"读取品牌补齐配置失败: {e}")
        return {}


def _dedupe_brands(brands):
    """按 value 去重，value 相同保留第一个；再按 name/value 兜底去重"""
    seen_value = set()
    seen_pair = set()
    out = []
    for b in brands or []:
        try:
            name = (b.get("name") or "").strip()
            value = int(b.get("value"))
        except Exception:
            continue
        if not name or not value:
            continue
        if value in seen_value:
            continue
        pair = (_normalize_brand_name(name), value)
        if pair in seen_pair:
            continue
        seen_value.add(value)
        seen_pair.add(pair)
        out.append({"name": name, "value": value})
    return out


# ============================================================
# 断点续爬
# ============================================================
def load_existing_records():
    """加载已有CSV记录，返回已爬取的 Foxway SKU 集合（价格不为空才算完成）"""
    done = set()
    if not os.path.exists(CSV_FILE):
        return done
    try:
        with open(CSV_FILE, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                price = (row.get("Foxway Price (Grade A)", "") or "").strip()
                if price:
                    sku = (row.get("Foxway SKU", "") or "").strip()
                    if sku:
                        done.add(sku)
        print(f"已加载 {len(done)} 条有效历史记录")
    except Exception as e:
        print(f"读取历史记录失败: {e}")
    return done


def append_record_to_csv(record):
    """追加一条记录到CSV"""
    file_exists = os.path.exists(CSV_FILE)
    try:
        with open(CSV_FILE, "a", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            if not file_exists:
                writer.writeheader()
            writer.writerow({k: record.get(k, '') for k in CSV_COLUMNS})
    except Exception as e:
        print(f"  保存记录失败: {e}")


# ============================================================
# API调用
# ============================================================
def build_foxway_sku(brand: str, model: str, storage: str) -> str:
    """
    生成模板里的 Foxway SKU：把“型号 + 存储”合并到一个单元格。

    规则（尽量避免重复）：
    - 如果 model 里没有 brand，则前置 brand
    - 如果 storage 不为空且 model 里不包含 storage，则追加 storage
    """
    brand = (brand or "").strip()
    model = (model or "").strip()
    storage = (storage or "").strip()

    parts = []
    if model:
        if brand and _normalize_brand_name(brand) not in _normalize_brand_name(model):
            parts.append(brand)
        parts.append(model)
    elif brand:
        parts.append(brand)

    sku = " ".join([p for p in parts if p]).strip()
    if storage:
        if _normalize_brand_name(storage) not in _normalize_brand_name(sku):
            sku = f"{sku} {storage}".strip()
    sku = re.sub(r"\s+", " ", sku).strip()
    return sku


def create_session():
    """创建模拟Chrome TLS指纹的会话，并预热获取cookie"""
    session = cffi_requests.Session(impersonate="chrome120")
    session.headers.update(HEADERS)

    # 0) 如存在浏览器导出的 cookies，则优先注入（可绕过WAF/JS挑战）
    cookies = load_session_cookies()
    if cookies:
        for k, v in cookies.items():
            try:
                session.cookies.set(k, v)
            except Exception:
                pass

    # 预热：优先访问 trade-in-grading 页面（你在 test_api.py 中验证该路径更稳定），
    # 让服务端下发必要 cookie/会话；部分网络环境下 standard-trade-in 会被 CF 直接 403。
    _warmup_urls = [
        f"{GRADING_URL}?modelId=68399",
        base_url,
    ]
    warmup_ok = False
    last_status = None
    for u in _warmup_urls:
        try:
            r = session.get(u, headers=_merged_headers(session, GET_WARMUP_HEADERS), timeout=30, allow_redirects=True)
            last_status = r.status_code
            if r.status_code < 400:
                warmup_ok = True
                break
            ct = r.headers.get("content-type", "")
            print(f"  预热访问失败: HTTP {r.status_code} ct={ct} url={u}")
        except Exception as e:
            print(f"  预热访问异常: {e} url={u}")

    # 如果预热依旧被 Cloudflare 403 拦截，则尝试用真实浏览器拿到 challenge 通过后的 cookies（关键是 cf_clearance）
    # 注意：本地可能已有 session_cookies.json，但如果缺少 cf_clearance，仍然无法访问 API，需要重新获取。
    has_clearance = bool((cookies or {}).get("cf_clearance"))
    if not warmup_ok and last_status == 403 and not has_clearance:
        enable_selenium = (os.getenv("ENABLE_SELENIUM_COOKIE", "").strip() == "1")
        if not enable_selenium:
            print("  预热被403拦截：这通常是 Cloudflare/WAF 挑战页，纯 headers/TLS 指纹不一定能绕过。")
            print("  修复方式（推荐其一）：")
            print("  1) 手动：用 Chrome 正常打开以下任意页面，通过挑战后导出 cookies 到 scripy/api/session_cookies.json，再重跑。")
            print(f"     - {GRADING_URL}?modelId=68399")
            print(f"     - {base_url}")
            print("  2) 自动：设置环境变量 ENABLE_SELENIUM_COOKIE=1，让脚本打开真实浏览器等待拿到 cf_clearance。")
        else:
            print("  预热被403拦截，尝试使用Selenium获取通过挑战后的会话cookies（需要拿到 cf_clearance）...")
            selenium_cookies = get_cookies_via_selenium(f"{GRADING_URL}?modelId=68399")
            if selenium_cookies:
                save_session_cookies(selenium_cookies)
                for k, v in selenium_cookies.items():
                    try:
                        session.cookies.set(k, v)
                    except Exception:
                        pass

                # 注入后再预热一次
                for u in _warmup_urls:
                    try:
                        r = session.get(u, headers=_merged_headers(session, GET_WARMUP_HEADERS), timeout=30, allow_redirects=True)
                        if r.status_code < 400:
                            warmup_ok = True
                            break
                        ct = r.headers.get("content-type", "")
                        print(f"  二次预热失败: HTTP {r.status_code} ct={ct} url={u}")
                    except Exception as e:
                        print(f"  二次预热异常: {e} url={u}")

                if not warmup_ok:
                    # 给出明确提示：大概率没有拿到 cf_clearance
                    if "cf_clearance" not in (selenium_cookies or {}):
                        print("  提示：Selenium 拿到的 cookies 里没有 cf_clearance，通常意味着挑战未通过（headless 更容易失败）。")
                        print("  你可以尝试：")
                        print("  - 设置 SELENIUM_HEADLESS=0（或不设置，默认自动在检测到403时用有头模式）")
                        print("  - 设置 SELENIUM_USER_DATA_DIR 指向你本机 Chrome 用户目录，复用已登录/已通过挑战的真实配置文件")
    return session


def _refresh_session_cookies(session):
    """当 API 返回 403 时，尝试通过预热页面刷新 cookie，再重试一次。"""
    try:
        r = session.get(
            f"{GRADING_URL}?modelId=68399",
            headers=_merged_headers(session, GET_WARMUP_HEADERS),
            timeout=30,
            allow_redirects=True,
        )
        if r.status_code >= 400:
            # 输出关键调试信息，便于判断是否被WAF/风控拦截
            try:
                ct = r.headers.get("content-type", "")
                server = r.headers.get("server", "")
                cf_ray = r.headers.get("cf-ray", "")
                try:
                    ck_count = len(getattr(session, "cookies", {}) or {})
                except Exception:
                    ck_count = -1
                print(f"  刷新cookie失败: HTTP {r.status_code} ct={ct} server={server} cf-ray={cf_ray}")
                if ck_count >= 0:
                    print(f"  当前cookies数量: {ck_count}")
                body = (r.text or "").strip().replace("\n", " ")
                if body:
                    print(f"  响应片段: {body[:300]}")
            except Exception:
                pass
            return False
        return True
    except Exception as e:
        print(f"  刷新cookie异常: {e}")
        return False


def get_cookies_via_selenium(url: str):
    """
    用真实浏览器跑一次页面，获取通过WAF/JS挑战后的cookies。
    返回 cookies dict；失败返回 None。

    注意：这不是“爬页面”，只是拿到可用会话再走API。
    """
    try:
        # 延迟导入，避免在纯API可用时强依赖 selenium/chromedriver
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.support.ui import WebDriverWait

        chrome_options = Options()
        # Cloudflare 挑战对 headless 更敏感；检测到403时更建议用有头模式拿 cf_clearance。
        headless_env = os.getenv("SELENIUM_HEADLESS", "").strip()
        # 默认策略：如果用户没显式配置，则使用有头模式（更容易通过挑战）
        headless = (headless_env == "1")
        if headless:
            chrome_options.add_argument("--headless=new")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--disable-extensions")
        chrome_options.add_argument("--disable-infobars")
        chrome_options.add_argument(f"user-agent={HEADERS.get('User-Agent')}")
        # 可选：复用本机真实 Chrome 配置文件（通过挑战后更稳定）
        user_data_dir = os.getenv("SELENIUM_USER_DATA_DIR", "").strip()
        if user_data_dir:
            chrome_options.add_argument(f"--user-data-dir={user_data_dir}")
            profile_dir = os.getenv("SELENIUM_PROFILE_DIR", "").strip()
            if profile_dir:
                chrome_options.add_argument(f"--profile-directory={profile_dir}")

        driver = webdriver.Chrome(options=chrome_options)
        try:
            driver.get(url)
            # 等待挑战完成：优先等待 cf_clearance 出现；否则等待页面不再是 challenge 文案
            def _has_clearance(d):
                try:
                    for c in (d.get_cookies() or []):
                        if c.get("name") == "cf_clearance" and c.get("value"):
                            return True
                except Exception:
                    return False
                return False

            got_clearance = False
            try:
                got_clearance = WebDriverWait(driver, 60).until(_has_clearance)
            except Exception:
                got_clearance = False

            if not got_clearance:
                # 兜底再等一会（有时无 cf_clearance，但会下发 __cf_bm 等；仍可能不够用）
                time.sleep(8)

            jar = driver.get_cookies() or []
            cookies = {c.get("name"): c.get("value") for c in jar if c.get("name") and c.get("value")}
            if cookies:
                if "cf_clearance" in cookies:
                    print("  Selenium 已获取 cf_clearance，后续API应可访问。")
                else:
                    print("  Selenium 未获取 cf_clearance（可能仍未通过挑战），API 可能继续403。")
            return cookies or None
        finally:
            try:
                driver.quit()
            except Exception:
                pass
    except Exception as e:
        print(f"  Selenium 获取cookie失败: {e}")
        return None


def load_session_cookies():
    """
    从 session_cookies.json 加载 cookies 注入到会话。

    支持两种格式：
    1) dict: {"cookie_name": "cookie_value", ...}
    2) list: [{"name":"xxx","value":"yyy"}, ...]（Chrome导出常见格式）

    放置路径：scripy/api/session_cookies.json
    """
    if not os.path.exists(SESSION_COOKIES_FILE):
        return None
    try:
        with open(SESSION_COOKIES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items() if k and v is not None}
        if isinstance(data, list):
            out = {}
            for it in data:
                if not isinstance(it, dict):
                    continue
                name = it.get("name")
                value = it.get("value")
                if name and value is not None:
                    out[str(name)] = str(value)
            return out or None
    except Exception as e:
        print(f"读取 session_cookies.json 失败: {e}")
        return None


def save_session_cookies(cookies: dict):
    """将 cookies 保存到 session_cookies.json，便于后续复用。"""
    try:
        if not cookies:
            return
        with open(SESSION_COOKIES_FILE, "w", encoding="utf-8") as f:
            json.dump(cookies, f, ensure_ascii=False, indent=2)
        print(f"  已写入会话cookies: {SESSION_COOKIES_FILE}")
    except Exception as e:
        print(f"写入 session_cookies.json 失败: {e}")


def api_post(session, endpoint, data):
    """调用Foxway后端API（POST）"""
    url = API_BASE + endpoint
    for attempt in range(2):
        try:
            r = session.post(
                url,
                json=data,
                headers=_merged_headers(session, API_POST_HEADERS),
                timeout=30,
                allow_redirects=True,
            )
            if r.status_code == 403 and attempt == 0:
                _refresh_session_cookies(session)
                continue

            if r.status_code >= 400:
                # 输出关键调试信息，便于判断是否被WAF/风控拦截
                try:
                    ct = r.headers.get("content-type", "")
                    server = r.headers.get("server", "")
                    cf_ray = r.headers.get("cf-ray", "")
                    try:
                        ck_count = len(getattr(session, "cookies", {}) or {})
                    except Exception:
                        ck_count = -1
                    print(f"  API调用失败 [{endpoint}]: HTTP {r.status_code} ct={ct} server={server} cf-ray={cf_ray}")
                    if ck_count >= 0:
                        print(f"  当前cookies数量: {ck_count}")
                    body = (r.text or "").strip().replace("\n", " ")
                    if body:
                        print(f"  响应片段: {body[:300]}")
                except Exception:
                    pass
                return None
            return r.json()
        except Exception as e:
            print(f"  API调用失败 [{endpoint}]: {e}")
            return None
    return None


def get_brands(session):
    """获取Smartphones分类下的所有品牌"""
    data = {"step": "manufacturers", "group": GROUP_SMARTPHONES}
    result = api_post(session, "step-search", data)
    if not result:
        return []

    brands = []

    # 1) JSON直出（有些实现会直接返回 manufacturers 列表）
    for key in ("manufacturers", "Manufacturers", "manufacturer", "Manufacturer"):
        arr = result.get(key)
        if isinstance(arr, list) and arr:
            for it in arr:
                if not isinstance(it, dict):
                    continue
                name = it.get("name") or it.get("Name") or it.get("ManufacturerName") or it.get("title") or ""
                value = it.get("value") or it.get("Value") or it.get("ManufacturerId") or it.get("id") or it.get("Id")
                try:
                    if name and value is not None:
                        brands.append({"name": str(name).strip(), "value": int(value)})
                except Exception:
                    continue

    # 2) HTML解析（按钮/下拉/隐藏卡片等）
    content = result.get("content", "") or ""
    if content:
        soup = BeautifulSoup(content, "html.parser")

        # 2.1 按钮（你当前只覆盖了这一种）
        for btn in soup.select("[data-type='manufacturer'][data-value]"):
            name_elem = btn.select_one(".card__title")
            name = name_elem.get_text(strip=True) if name_elem else btn.get_text(strip=True)
            value = btn.get("data-value", "")
            try:
                if name and value:
                    brands.append({"name": name, "value": int(value)})
            except Exception:
                continue

        # 2.2 下拉 option（有些“输入框/可搜索下拉”会把品牌放在 option 里）
        for opt in soup.select("select option[value]"):
            value = (opt.get("value") or "").strip()
            name = opt.get_text(strip=True)
            if not name or name in ("–", "-"):
                continue
            if not value or not re.fullmatch(r"\d+", value):
                continue
            brands.append({"name": name, "value": int(value)})

        # 2.3 script里埋的JSON（兜底：抓 ManufacturerId/Name 这种字段对）
        script_text = "\n".join([s.get_text("\n", strip=False) for s in soup.find_all("script")])
        if script_text:
            # 尝试匹配类似 {"ManufacturerId":123,"Name":"vivo"}
            for m in re.finditer(r'"ManufacturerId"\s*:\s*(\d+)[^\\n\\r]{0,200}?"(?:Name|ManufacturerName)"\s*:\s*"([^"]+)"', script_text):
                try:
                    value = int(m.group(1))
                    name = m.group(2).strip()
                    if name and value:
                        brands.append({"name": name, "value": value})
                except Exception:
                    continue

    brands = _dedupe_brands(brands)

    # 3) 手工补齐（brand_overrides.json）
    overrides = load_brand_overrides()
    if overrides:
        existing_norm = {_normalize_brand_name(b["name"]) for b in brands}
        for norm_name, value in overrides.items():
            if norm_name in existing_norm:
                continue
            brands.append({"name": norm_name, "value": int(value)})
        brands = _dedupe_brands(brands)

    return brands


def get_models(session, brand_value):
    """获取指定品牌的所有型号和容量（含价格）"""
    data = {
        "step": "items",
        "group": GROUP_SMARTPHONES,
        "manufacturer": brand_value,
    }
    result = api_post(session, "step-search", data)
    if not result:
        return []

    models_data = result.get("models", [])

    models = []
    for m in models_data:
        model_info = {
            "name": m.get("ItemName", ""),
            "id": m.get("ItemId", ""),
            "price": m.get("Price"),
            "currency": m.get("CurrencySymbol", "\u20ac"),
            "subitems": [],
        }
        # SubItems是容量列表，每个SubItem直接包含Price
        for sub in m.get("SubItems", []):
            model_info["subitems"].append({
                "id": sub.get("Id", ""),
                "name": sub.get("ProductName", ""),
                "price": sub.get("Price"),
            })
        models.append(model_info)
    return models


def extract_storage_from_text(text):
    """从容量选项文本中提取存储容量部分"""
    match = re.search(r'(\d+\s*(?:GB|TB)(?:\s*\(.*?\))?)', text, re.I)
    if match:
        return match.group(1).strip()
    return text


# ============================================================
# 主流程
# ============================================================
def scrape_all_phones():
    """爬取所有手机价格数据"""
    done_keys = load_existing_records()
    new_count = 0
    skip_count = 0

    session = create_session()

    print(f"\n获取品牌列表...")
    brands = get_brands(session)
    print(f"找到 {len(brands)} 个品牌:")
    for b in brands:
        print(f"  - {b['name']} (id={b['value']})")

    if not brands:
        print("未找到品牌，退出")
        return

    for brand_idx, brand in enumerate(brands, 1):
        brand_name = brand['name']
        brand_value = brand['value']
        print(f"\n{'='*50}")
        print(f"[{brand_idx}/{len(brands)}] 品牌: {brand_name}")
        print(f"{'='*50}")

        models = get_models(session, brand_value)
        print(f"  找到 {len(models)} 个型号")

        brand_count = 0
        for model_idx, model in enumerate(models, 1):
            model_name = model['name']
            subitems = model['subitems']

            if subitems:
                line_parts = []
                for sub in subitems:
                    storage = extract_storage_from_text(sub['name'])
                    foxway_sku = build_foxway_sku(brand_name, model_name, storage)

                    if foxway_sku in done_keys:
                        skip_count += 1
                        line_parts.append(f"{storage}:跳过")
                        continue

                    # 价格直接从API返回的SubItem中获取
                    price = sub.get('price')
                    price_str = str(price) if price is not None else ''

                    record = {
                        "Foxway SKU": foxway_sku,
                        "Foxway Price (Grade A)": price_str,
                        "SKU Clean (Internal)": "",
                        "Mapping SKU (Message)": "",
                        "SKU Clean (Mapped)": "",
                        "Reference Price (Foxway)": price_str,
                    }
                    append_record_to_csv(record)
                    done_keys.add(foxway_sku)
                    new_count += 1
                    brand_count += 1

                    line_parts.append(f"{storage}:{price_str or '-'}€")

                print(f"  [{model_idx}/{len(models)}] {model_name} -> {' | '.join(line_parts)}")
            else:
                # 无容量选择，价格从model级别获取
                storage = ''
                storage_match = re.search(r'(\d+\s*GB)', model_name)
                if storage_match:
                    storage = storage_match.group(1)

                key = (brand_name, model_name, storage)
                foxway_sku = build_foxway_sku(brand_name, model_name, storage)
                if foxway_sku in done_keys:
                    skip_count += 1
                    print(f"  [{model_idx}/{len(models)}] {model_name} -> 跳过")
                    continue

                price = model.get('price')
                price_str = str(price) if price is not None else ''

                record = {
                    "Foxway SKU": foxway_sku,
                    "Foxway Price (Grade A)": price_str,
                    "SKU Clean (Internal)": "",
                    "Mapping SKU (Message)": "",
                    "SKU Clean (Mapped)": "",
                    "Reference Price (Foxway)": price_str,
                }
                append_record_to_csv(record)
                done_keys.add(foxway_sku)
                new_count += 1
                brand_count += 1

                print(f"  [{model_idx}/{len(models)}] {model_name} -> {price_str or '-'}€")

        print(f"  本品牌新增 {brand_count} 条记录")

    print(f"\n{'='*50}")
    print(f"爬取完成！新增: {new_count} 条 | 跳过: {skip_count} 条 | 总计: {len(done_keys)} 条")


def export_to_excel():
    """将CSV转换为Excel（保持模板列名与顺序）"""
    if not os.path.exists(CSV_FILE):
        print("没有CSV数据可导出")
        return

    df = pd.read_csv(CSV_FILE, encoding="utf-8-sig")
    # 确保列顺序与模板一致（缺列补空）
    for col in CSV_COLUMNS:
        if col not in df.columns:
            df[col] = ""
    df = df[CSV_COLUMNS]
    df.to_excel(XLSX_FILE, index=False, engine="openpyxl")
    print(f"数据已导出到 {XLSX_FILE}，共 {len(df)} 条记录")


def main():
    print("=" * 50)
    print("MediaMarkt 手机价格爬虫（API版）")
    print("=" * 50)

    start_time = time.time()
    scrape_all_phones()
    export_to_excel()
    elapsed = time.time() - start_time
    print(f"\n总耗时: {elapsed:.1f}秒")


if __name__ == "__main__":
    main()