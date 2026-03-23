"""用curl_cffi模拟Chrome TLS指纹，测试grading API端点"""
import re
import pathlib
from curl_cffi import requests as cffi_requests

OUT_DIR = pathlib.Path(r"D:\Pycode\LingGuang\scripy")
API_BASE = "https://vendermovil.mediamarkt.es/wp-json/api/v1/"
GRADING_URL = "https://vendermovil.mediamarkt.es/trade-in-grading/"

lines = []

try:
    session = cffi_requests.Session(impersonate="chrome120")

    # 1. 先访问grading页面，检查HTML中是否有价格
    r1 = session.get(f"{GRADING_URL}?modelId=68399", timeout=30)
    lines.append(f"=== Grading HTML (curl_cffi) ===")
    lines.append(f"status={r1.status_code}, len={len(r1.text)}")
    
    match_price = re.search(r'side__price[^>]*>(.*?)</div>', r1.text)
    lines.append(f"side__price: [{match_price.group(1).strip() if match_price else 'NOT_FOUND'}]")
    
    match_euro = re.search(r'(\d+)\s*\u20ac', r1.text)
    lines.append(f"euro: [{match_euro.group(0) if match_euro else 'NOT_FOUND'}]")

    # 保存HTML用于分析
    (OUT_DIR / "debug_grading_cffi.html").write_text(r1.text, encoding="utf-8")

    # 2. 测试grading API端点
    lines.append(f"\n=== API Tests ===")
    endpoints = [
        ("GET", "grading"),
        ("GET", "grading/68399"),
        ("GET", "grading?modelId=68399"),
    ]
    for method, endpoint in endpoints:
        url = API_BASE + endpoint
        try:
            r = session.get(url, timeout=15)
            body = r.text[:800] if len(r.text) > 800 else r.text
            lines.append(f"\n{method} {endpoint} -> {r.status_code}")
            lines.append(f"  {body}")
        except Exception as e:
            lines.append(f"\n{method} {endpoint} -> ERROR: {e}")

    # 3. 测试POST grading
    lines.append(f"\n=== POST Tests ===")
    post_tests = [
        ("grading", {"modelId": 68399}),
        ("grading", {"modelId": "68399"}),
        ("step-search", {"step": "items", "group": 1, "manufacturer": 116}),
    ]
    for endpoint, data in post_tests:
        url = API_BASE + endpoint
        try:
            r = session.post(url, json=data, timeout=15)
            body = r.text[:800] if len(r.text) > 800 else r.text
            lines.append(f"\nPOST {endpoint} {data} -> {r.status_code}")
            lines.append(f"  {body}")
        except Exception as e:
            lines.append(f"\nPOST {endpoint} -> ERROR: {e}")

    (OUT_DIR / "test_result.txt").write_text("\n".join(lines), encoding="utf-8")

except Exception as e:
    import traceback
    (OUT_DIR / "test_error.txt").write_text(traceback.format_exc(), encoding="utf-8")
