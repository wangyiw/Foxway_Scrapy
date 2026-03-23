"""分析MediaMarkt网站的API接口"""
import requests
import re
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(SCRIPT_DIR, "api_analysis.txt")
HTML_OUT = os.path.join(SCRIPT_DIR, "page_src.html")

try:
    url = "https://vendermovil.mediamarkt.es/standard-trade-in/"
    r = requests.get(url, timeout=30)
    html = r.text

    lines = []
    lines.append(f"HTML length: {len(html)}")
    lines.append(f"Status: {r.status_code}")

    with open(HTML_OUT, "w", encoding="utf-8") as f:
        f.write(html)
    lines.append(f"HTML saved to {HTML_OUT}")

    # 找所有script标签的src
    srcs = re.findall(r'<script[^>]*src=["\']([^"\']+ )["\']', html)
    lines.append(f"\nExternal JS ({len(srcs)}):")
    for s in srcs:
        lines.append(f"  {s}")

    # 找内联script
    inline_scripts = re.findall(r'<script[^>]*>(.*?)</script>', html, re.DOTALL)
    lines.append(f"\nInline scripts: {len(inline_scripts)}")
    for i, script in enumerate(inline_scripts):
        if len(script.strip()) > 10:
            lines.append(f"\n--- Script #{i} (len={len(script)}) ---")
            lines.append(script[:3000])

    # 搜索所有URL
    all_urls = re.findall(r'https?://[^"\'\'\s<>]+', html)
    lines.append(f"\nAll URLs ({len(all_urls)}):")
    for u in sorted(set(all_urls)):
        lines.append(f"  {u}")

    result = "\n".join(lines)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(result)
    
    # 用ascii输出避免编码问题
    import sys
    sys.stdout.buffer.write(f"OK wrote {len(result)} bytes to {OUT}\n".encode('ascii', 'replace'))

except Exception as e:
    import sys, traceback
    sys.stderr.write(f"ERROR: {e}\n")
    traceback.print_exc()
