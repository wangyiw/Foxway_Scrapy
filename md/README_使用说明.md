# MediaMarkt 手机价格爬虫 - 使用说明

## 重构说明

脚本已重构为**类结构**，解决了以下问题：

### ✅ 已解决的问题

1. **保存记录失败问题**
   - 原因：CSV文件被Excel或其他程序打开时无法写入
   - 解决方案：
     - 添加批量写入缓冲机制（默认50条一批）
     - 文件占用时自动重试（最多3次，间隔2秒）
     - 详细的错误提示

2. **API调用失败兜底**
   - 自动重试机制（默认3次）
   - 403错误特殊处理（预热重试）
   - 网络异常自动等待重试
   - 详细的日志记录

3. **类结构重构**
   - 所有功能封装在 `MobileSearch` 类中
   - 便于扩展和调用
   - 支持多实例运行
   - 配置参数化

## 文件说明

- `mobileSeaarch_v2.py` - 重构后的类结构版本（推荐使用）
- `mobileSeaarch.py` - 原版本（保留作为备份）
- `run_scraper.py` - 命令行运行脚本
- `brand_overrides.json` - 品牌ID补齐配置（可选）

## 使用方法

### 方式1: 使用命令行脚本（推荐）

```bash
# 抓取所有品牌
python run_scraper.py --brands all

# 抓取指定品牌
python run_scraper.py --brands Samsung Apple

# 抓取单个品牌
python run_scraper.py --brands Samsung

# 使用代理
python run_scraper.py --brands Samsung --proxy-http http://127.0.0.1:7890

# 指定输出目录
python run_scraper.py --brands all --output-dir D:\output
```

### 方式2: 在代码中调用

```python
from mobileSeaarch_v2 import MobileSearch

# 创建爬虫实例
scraper = MobileSearch(
    output_dir="D:/output",  # 可选，默认为脚本所在目录
    proxy_http="http://127.0.0.1:7890",  # 可选
    proxy_https="http://127.0.0.1:7890"  # 可选
)

# 抓取所有品牌
scraper.run("all")

# 或抓取指定品牌
scraper.run(["Samsung", "Apple", "Google"])

# 或抓取单个品牌
scraper.run("Samsung")
```

### 方式3: 按品牌分批抓取（避免中断）

```python
from mobileSeaarch_v2 import MobileSearch

scraper = MobileSearch()

# 第一批：抓取主流品牌
scraper.run(["Samsung", "Apple"])

# 第二批：抓取其他品牌
scraper.run(["Xiaomi", "OPPO", "Google"])
```

## 支持的品牌列表

```
Apple, Samsung, Oneplus, Google, OPPO, Xiaomi,
Motorola, Asus, Realme, ZTE, vivo, TCL, Honor
```

## 配置说明

### 代理配置

**方式1: 环境变量**
```bash
set HTTP_PROXY=http://127.0.0.1:7890
set HTTPS_PROXY=http://127.0.0.1:7890
python run_scraper.py --brands all
```

**方式2: 命令行参数**
```bash
python run_scraper.py --brands all --proxy-http http://127.0.0.1:7890
```

**方式3: 代码中设置**
```python
scraper = MobileSearch(
    proxy_http="http://127.0.0.1:7890",
    proxy_https="http://127.0.0.1:7890"
)
```

### 品牌ID补齐配置

如果某些品牌无法自动识别，可创建 `brand_overrides.json`：

```json
{
  "vivo": 123,
  "TCL": 456,
  "Honor": 789
}
```

## 输出文件

- `mobile_prices_out.csv` - CSV格式数据
- `mobile_prices_out.xlsx` - Excel格式数据（自动生成）

## 核心特性

### 1. 完整数据抓取

- ✅ 下拉列表中的SKU
- ✅ 搜索框中的SKU（如 Samsung S20 FE 的所有变体）
- ✅ 自动去重
- ✅ 断点续爬

### 2. 双重搜索策略

- **策略1**: 从下拉列表提取型号名称
- **策略2**: 使用预定义关键词搜索（不依赖下拉列表）

### 3. 异常处理

- 文件占用自动重试
- API调用失败重试
- 网络异常兜底
- 详细的错误日志

### 4. 批量写入优化

- 默认50条记录一批写入
- 减少文件IO次数
- 降低文件占用冲突

## 常见问题

### Q1: 保存记录失败 - Permission denied

**原因**: CSV文件被Excel或其他程序打开

**解决方案**:
1. 关闭所有打开该CSV文件的程序
2. 脚本会自动重试3次
3. 如果仍失败，数据会保留在缓冲区，下次运行时继续

### Q2: API调用失败 - 网络连接异常

**原因**: 
- 网络不稳定
- 需要VPN访问
- 代理配置错误

**解决方案**:
1. 检查网络连接
2. 配置正确的代理
3. 脚本会自动重试，等待网络恢复

### Q3: 某些品牌抓取不到数据

**原因**: 品牌ID无法自动识别

**解决方案**:
1. 查看日志中的品牌列表
2. 创建 `brand_overrides.json` 手动配置品牌ID

### Q4: 如何只抓取某几个品牌？

```bash
# 方法1: 命令行
python run_scraper.py --brands Samsung Apple

# 方法2: 代码
scraper.run(["Samsung", "Apple"])
```

### Q5: 如何避免抓取中断导致数据丢失？

脚本支持**断点续爬**：
- 已抓取的SKU会自动跳过
- 可以随时中断，下次继续
- 建议按品牌分批抓取

## 性能优化建议

1. **按品牌分批抓取**：避免一次性抓取所有品牌导致中断
2. **关闭CSV文件**：确保文件未被其他程序打开
3. **稳定网络**：使用稳定的VPN或代理
4. **调整延迟**：如遇频率限制，可在代码中增加 `time.sleep()` 时间

## 日志说明

```
2026-03-22 17:10:08 | INFO | Samsung 添加通用搜索关键词: 10 个
2026-03-22 17:10:13 | INFO | 搜索型号变体: S20
2026-03-22 17:10:20 | INFO | 搜索关键词 'S20' 找到 15 个型号
2026-03-22 17:10:25 | INFO | manufacturer_id=123 合并后共 45 个型号（下拉: 30, 搜索: 20）
2026-03-22 17:10:30 | INFO | 成功写入 50 条记录
2026-03-22 17:10:35 | INFO | Samsung: 新增 98 条 | 跳过 8 条 | 无价格 0 条
```

## 技术支持

如遇问题，请查看日志输出，包含详细的错误信息和调试数据。
