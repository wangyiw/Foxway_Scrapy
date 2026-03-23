# MediaMarkt 手机价格爬虫 - 技术文档

## 概述

本项目包含两个爬虫脚本，用于从 MediaMarkt 西班牙二手回收平台（vendermovil.mediamarkt.es）抓取手机型号及对应回收价格，并保存为 Excel 表格。

| 脚本 | 方式 | 速度 | 依赖 |
|------|------|------|------|
| `mobilePrice.py` | Selenium 模拟浏览器 | ~4s/条 | selenium |
| `scripy_mobile.py` | 直接调用后端 API | **~0.01s/条** | curl_cffi |

---

## scripy_mobile.py（API 版，推荐）

### 核心原理

网站前端基于 WordPress + Foxway 白标主题构建，所有数据通过后端 REST API 加载。脚本直接调用这些 API，跳过前端渲染，速度提升 **100 倍以上**。

### 反爬绕过

网站对普通 `requests` 库的 TLS 指纹进行检测，会返回 SSL EOF 错误。使用 `curl_cffi` 库模拟 Chrome 120 的 TLS 指纹，成功绕过检测：

```python
from curl_cffi import requests as cffi_requests
session = cffi_requests.Session(impersonate="chrome120")
```

### 数据获取流程

```
┌─────────────────────────────────────────────────┐
│  POST wp-json/api/v1/step-search                │
│  Body: {step: "manufacturers", group: 1}        │
│  返回: HTML（包含品牌按钮列表）                    │
│  解析: BeautifulSoup 提取品牌名称和 ID            │
└──────────────────────┬──────────────────────────┘
                       │ 遍历每个品牌
                       ▼
┌─────────────────────────────────────────────────┐
│  POST wp-json/api/v1/step-search                │
│  Body: {step: "items", group: 1,                │
│         manufacturer: <brand_id>}               │
│  返回: JSON（包含型号列表，每个型号含价格）         │
└──────────────────────┬──────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────┐
│  直接从 JSON 中提取数据：                         │
│                                                 │
│  models[].ItemName     → 型号名称                │
│  models[].Price        → 型号基准价格（€）         │
│  models[].SubItems[]   → 不同容量/版本列表         │
│    .ProductName        → 完整产品名（含容量）       │
│    .Price              → 该容量对应的回收价格（€）   │
│                                                 │
│  ★ 价格直接在 API 响应中，无需访问其他页面          │
└─────────────────────────────────────────────────┘
```

### API 返回数据示例

```
POST /wp-json/api/v1/step-search
Body: {"step": "items", "group": 1, "manufacturer": 116}
```

响应（简化）：

```json
{
  "models": [
    {
      "ItemId": 57013,
      "ItemName": "iPhone Air",
      "Price": 593,
      "CurrencyIsoCode": "EUR",
      "CurrencySymbol": "€",
      "SubItems": [
        {
          "Id": 71807,
          "ProductName": "Apple iPhone Air 256GB",
          "Price": 593
        },
        {
          "Id": 71808,
          "ProductName": "Apple iPhone Air 512GB",
          "Price": 650
        }
      ]
    }
  ]
}
```

### 关键发现

1. **品牌列表**：`step-search` API 的 `manufacturers` 步骤返回 HTML，需用 BeautifulSoup 解析
2. **型号+价格**：`step-search` API 的 `items` 步骤返回 JSON，**直接包含 `Price` 字段**
3. **无需访问 grading 页面**：价格已在型号列表 API 中返回，省去了逐个访问定价页面的开销
4. **API 数据更全更新**：后端 API 返回的数据比前端页面渲染的更完整、更新更及时

---

## mobilePrice.py（Selenium 版）

### 工作流程

1. 启动 Chrome 浏览器（无头模式）
2. 访问主页 → 点击 Smartphones 分类 → 遍历品牌
3. 对每个品牌：选择型号 → 获取容量列表
4. 对每个容量：直接构造 `trade-in-grading/?modelId=XXX` URL 访问
5. 等待页面 JS 异步加载价格（`.side__price` 元素包含 `€` 符号）
6. 用正则提取价格数字

### 局限性

- 需要启动浏览器，资源消耗大
- 每条记录需 ~4 秒（网络请求 + JS 渲染等待）
- 价格由 JS 异步渲染，纯 HTTP 请求无法获取

---

## 共同特性

- **断点续爬**：实时保存 CSV，中断后自动跳过已有记录
- **价格校验**：价格为空的记录不计入已完成，下次运行会重新抓取
- **Excel 导出**：自动转换为中文列名的 `.xlsx` 文件

## 输出格式

| 品牌 | 型号 | 存储容量 | 价格(€) |
|------|------|----------|---------|
| Apple | iPhone Air | 256GB | 593 |
| Apple | iPhone Air | 512GB | 650 |
| Samsung | Galaxy S25 Ultra | 256GB | 530 |

## 运行方式

```bash
# API 版（推荐，速度快）
uv run python scripy/scripy_mobile.py

# Selenium 版（兼容性好）
uv run python scripy/mobilePrice.py
```

## 依赖

- `curl_cffi` — 模拟浏览器 TLS 指纹（API 版）
- `beautifulsoup4` — HTML 解析
- `pandas` + `openpyxl` — Excel 导出
- `selenium` — 浏览器自动化（Selenium 版）
