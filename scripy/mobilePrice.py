from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import Select
from selenium.common.exceptions import TimeoutException, StaleElementReferenceException
import pandas as pd
import time
import re
import os
import csv

base_url = "https://vendermovil.mediamarkt.es/standard-trade-in/"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_FILE = os.path.join(SCRIPT_DIR, "mobile_prices.csv")
XLSX_FILE = os.path.join(SCRIPT_DIR, "mobile_prices.xlsx")
CSV_COLUMNS = ['brand', 'model', 'storage', 'price(€)']
DEBUG = False  # 设为True开启调试输出


# ============================================================
# 断点续爬：读取已有CSV，返回已爬取的key集合
# ============================================================
def load_existing_records():
    """加载已有CSV记录，返回已爬取的 (brand, model, storage) 集合
    只有价格不为空的记录才算已完成，价格为空的会被重新抓取"""
    done = set()
    if not os.path.exists(CSV_FILE):
        return done
    try:
        with open(CSV_FILE, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                price = row.get('price(€)', '').strip()
                if price:
                    key = (row.get('brand', ''), row.get('model', ''), row.get('storage', ''))
                    done.add(key)
        print(f"已加载 {len(done)} 条有效历史记录，将跳过已爬取项")
    except Exception as e:
        print(f"读取历史记录失败: {e}")
    return done


def append_record_to_csv(record):
    """追加一条记录到CSV（实时保存）"""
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
# 浏览器操作
# ============================================================

def init_driver(headless=True):
    """初始化Chrome浏览器驱动
    默认为无头访问，本地调试时可设为False渲染页面"""
    chrome_options = Options()
    if headless:
        chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("--disable-extensions")
    chrome_options.add_argument("--disable-infobars")
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    # 禁用图片加载加快速度（不禁用CSS，否则display属性检测失效）
    prefs = {
        "profile.managed_default_content_settings.images": 2,
    }
    chrome_options.add_experimental_option("prefs", prefs)
    
    driver = webdriver.Chrome(options=chrome_options)
    driver.implicitly_wait(2)
    return driver


def click_element(driver, element):
    """安全点击元素"""
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});arguments[0].click();", element)


def click_smartphones_category(driver):
    """点击Smartphones分类按钮 (data-type='group' data-value='1')"""
    try:
        btn = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "button[data-type='group'][data-value='1']"))
        )
        click_element(driver, btn)
        # 等待品牌按钮出现代替固定sleep
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "button[data-type='manufacturer']"))
        )
        return True
    except Exception as e:
        print(f"  未找到Smartphones分类按钮: {e}")
        return False


def get_brand_buttons(driver):
    """获取所有品牌按钮信息 (data-type='manufacturer')"""
    brands = []
    btns = driver.find_elements(By.CSS_SELECTOR, "button[data-type='manufacturer']")
    for btn in btns:
        try:
            title_elem = btn.find_elements(By.CSS_SELECTOR, ".card__title")
            name = title_elem[0].text.strip() if title_elem else btn.text.strip()
            value = btn.get_attribute("data-value") or ""
            if name and value:
                brands.append({'name': name, 'value': value})
        except:
            continue
    return brands


def click_brand_button(driver, brand_value):
    """点击指定品牌按钮"""
    try:
        btn = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, f"button[data-type='manufacturer'][data-value='{brand_value}']"))
        )
        click_element(driver, btn)
        return True
    except Exception as e:
        print(f"    点击品牌按钮失败: {e}")
        return False


def wait_for_models_loaded(driver, timeout=10):
    """等待models下拉菜单被填充数据"""
    start = time.time()
    while time.time() - start < timeout:
        try:
            select_elem = driver.find_element(By.ID, "models")
            select = Select(select_elem)
            for opt in select.options:
                text = opt.text.strip()
                value = opt.get_attribute('value') or ''
                if text and text != '\u2013' and text != '-' and value:
                    return True
        except:
            pass
        time.sleep(1)
    return False


def get_models_from_select(driver):
    """从<select id='models'>获取型号列表"""
    models = []
    try:
        select_elem = driver.find_element(By.ID, "models")
        select = Select(select_elem)
        for opt in select.options:
            text = opt.text.strip()
            value = opt.get_attribute('value') or ''
            if text and text != '\u2013' and text != '-' and value:
                models.append({'name': text, 'value': value})
    except Exception as e:
        print(f"    获取型号列表失败: {e}")
    return models


def select_model_and_get_capacities(driver, model_value):
    """选择型号并获取容量列表"""
    capacities = []
    try:
        select_elem = driver.find_element(By.ID, "models")
        select = Select(select_elem)
        select.select_by_value(model_value)
        # 等待容量下拉或step-search-result出现
        time.sleep(1.5)
        
        # 检查是否有容量选择器
        cap_list = driver.find_element(By.ID, "capacities-list")
        display = cap_list.value_of_css_property("display")
        if display != "none":
            cap_select = driver.find_element(By.ID, "capacities")
            cap = Select(cap_select)
            for opt in cap.options:
                text = opt.text.strip()
                value = opt.get_attribute('value') or ''
                if text and text != '\u2013' and text != '-' and value:
                    # 从完整文本中提取容量部分（如 "Apple iPhone Air 256GB" -> "256GB"）
                    storage = extract_storage_from_text(text)
                    capacities.append({'name': storage, 'full_text': text, 'value': value})
    except Exception as e:
        print(f"      获取容量失败: {e}")
    return capacities


def extract_storage_from_text(text):
    """从容量选项文本中提取存储容量部分"""
    match = re.search(r'(\d+\s*(?:GB|TB)(?:\s*\(.*?\))?)', text, re.I)
    if match:
        return match.group(1).strip()
    return text


def select_capacity_and_get_price(driver, capacity_value):
    """选择容量后点击Choose链接跳转到grading页面，提取价格"""
    try:
        cap_select = driver.find_element(By.ID, "capacities")
        cap = Select(cap_select)
        cap.select_by_value(capacity_value)
        time.sleep(2)
        return click_choose_and_get_price(driver)
    except Exception as e:
        print(f"      获取价格失败: {e}")
    return None


def click_choose_and_get_price(driver):
    """点击Choose链接跳转到grading页面，提取价格"""
    try:
        # 等待 step-search-result 可见（同时检测style和offsetParent）
        visible = False
        try:
            WebDriverWait(driver, 10).until(
                lambda d: d.execute_script(
                    "var el = document.getElementById('step-search-result');"
                    "return el && el.style.display !== 'none' && el.offsetParent !== null;"
                )
            )
            visible = True
        except TimeoutException:
            # style检测失败，尝试只检测href是否已更新
            try:
                href = driver.execute_script(
                    "var link = document.querySelector('.step-search-result-link');"
                    "return link ? link.href : '';"
                )
                if href and href != '#' and 'trade-in-grading' in href:
                    visible = True
                    if DEBUG: print(f"        [debug] style检测失败但href已就绪: {href[:80]}")
            except:
                pass
        
        if not visible:
            if DEBUG: print(f"        [debug] step-search-result未变为可见")
            # 保存调试页面
            debug_file = os.path.join(SCRIPT_DIR, "debug_choose_fail.html")
            if not os.path.exists(debug_file):
                with open(debug_file, "w", encoding="utf-8") as f:
                    f.write(driver.page_source)
            return None
        
        # 获取Choose链接的href
        href = driver.execute_script(
            "var link = document.querySelector('.step-search-result-link');"
            "return link ? link.href : null;"
        )
        if DEBUG: print(f"        [debug] Choose href: {href}")
        
        if href and href != "#" and "trade-in-grading" in href:
            driver.get(href)
        else:
            # fallback: 直接点击
            choose_link = driver.find_element(By.CSS_SELECTOR, ".step-search-result-link")
            click_element(driver, choose_link)
        
        # 等待价格元素异步加载完成（关键：等待.side__price包含€符号）
        WebDriverWait(driver, 15).until(
            lambda d: d.execute_script(
                "var el = document.querySelector('.side__price') || document.querySelector('.price');"
                "return el && el.textContent && el.textContent.indexOf('\u20ac') > -1;"
            )
        )
        
        return extract_price(driver)
    except TimeoutException as e:
        if DEBUG: print(f"        [debug] 页面跳转超时, URL: {driver.current_url}")
    except Exception as e:
        print(f"      点击Choose失败: {e}")
    return None


def extract_price(driver):
    """从grading页面中提取价格"""
    try:
        # 用JS直接获取价格元素文本（最可靠，不受显示状态影响）
        price_text = driver.execute_script(
            "var el = document.querySelector('.side__price') || document.querySelector('.price');"
            "return el ? el.textContent.trim() : '';"
        )
        if price_text:
            match = re.search(r'([\d.,]+)\s*\u20ac', price_text)
            if match:
                return match.group(1).strip()
        
        # fallback: 正则匹配body文本
        page_text = driver.find_element(By.TAG_NAME, "body").text
        price_patterns = [
            re.compile(r'Valor.*?(?:es|estimado).*?de\s*([\d.,]+)\s*\u20ac', re.I),
            re.compile(r'([\d.,]+)\s*\u20ac'),
        ]
        for pattern in price_patterns:
            match = pattern.search(page_text)
            if match:
                return match.group(1).strip()
        
        if DEBUG: print(f"        [debug] 未匹配到价格, URL: {driver.current_url}")
    except Exception as e:
        if DEBUG: print(f"        [debug] extract_price异常: {e}")
    return None


def navigate_to_brand(driver, brand_value):
    """从主页导航到指定品牌的型号选择页"""
    driver.get(base_url)
    WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, "button[data-type='group']"))
    )
    if not click_smartphones_category(driver):
        return False
    if not click_brand_button(driver, brand_value):
        return False
    return wait_for_models_loaded(driver)


# ============================================================
# 主流程
# ============================================================
def scrape_all_phones():
    """爬取所有手机价格数据"""
    # 加载历史记录用于断点续爬
    done_keys = load_existing_records()
    new_count = 0
    skip_count = 0

    print("正在初始化浏览器...")
    driver = init_driver()
    
    try:
        # 访问主页 → 点击 Smartphones
        print(f"\n访问 {base_url}")
        driver.get(base_url)
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "button[data-type='group']"))
        )
        
        print("点击 Smartphones 分类...")
        if not click_smartphones_category(driver):
            print("无法找到 Smartphones 分类，退出")
            return
        
        # 获取品牌列表
        brands = get_brand_buttons(driver)
        print(f"\n找到 {len(brands)} 个品牌:")
        for b in brands:
            print(f"  - {b['name']} (id={b['value']})")
        
        if not brands:
            print("未找到品牌按钮")
            debug_file = os.path.join(SCRIPT_DIR, "debug_no_brands.html")
            with open(debug_file, "w", encoding="utf-8") as f:
                f.write(driver.page_source)
            return
        
        # 遍历品牌
        for brand_idx, brand in enumerate(brands, 1):
            brand_name = brand['name']
            brand_value = brand['value']
            print(f"\n{'='*50}")
            print(f"[{brand_idx}/{len(brands)}] 品牌: {brand_name}")
            print(f"{'='*50}")
            
            try:
                # 导航到品牌
                if brand_idx == 1:
                    click_brand_button(driver, brand_value)
                    if not wait_for_models_loaded(driver):
                        print("  型号列表未加载，跳过")
                        continue
                else:
                    if not navigate_to_brand(driver, brand_value):
                        print("  导航到品牌失败，跳过")
                        continue
                
                # 获取型号列表
                models = get_models_from_select(driver)
                print(f"  找到 {len(models)} 个型号")
                if not models:
                    continue
                
                brand_count = 0
                
                for model_idx, model in enumerate(models, 1):
                    model_name = model['name']
                    model_value = model['value']
                    
                    # 重新导航到品牌（确保状态干净）
                    if model_idx > 1:
                        if not navigate_to_brand(driver, brand_value):
                            print(f"  [{model_idx}/{len(models)}] {model_name} -> 导航失败")
                            continue
                    
                    # 选择型号并获取容量
                    capacities = select_model_and_get_capacities(driver, model_value)
                    
                    if capacities:
                        # 有容量选择
                        line_parts = []
                        for cap_idx, cap in enumerate(capacities):
                            key = (brand_name, model_name, cap['name'])
                            if key in done_keys:
                                skip_count += 1
                                line_parts.append(f"{cap['name']}:跳过")
                                continue
                            
                            # 每次都重新导航 + 选型号 + 选容量 + 点Choose跳转
                            navigate_to_brand(driver, brand_value)
                            select_model_and_get_capacities(driver, model_value)
                            
                            price = select_capacity_and_get_price(driver, cap['value'])
                            
                            record = {
                                'brand': brand_name,
                                'model': model_name,
                                'storage': cap['name'],
                                'price(€)': price or '',
                            }
                            append_record_to_csv(record)
                            done_keys.add(key)
                            new_count += 1
                            brand_count += 1
                            
                            line_parts.append(f"{cap['name']}:{price or '-'}€")
                        
                        print(f"  [{model_idx}/{len(models)}] {model_name} -> {' | '.join(line_parts)}")
                    else:
                        # 无容量选择，直接点Choose跳转
                        storage = ''
                        storage_match = re.search(r'(\d+\s*GB)', model_name)
                        if storage_match:
                            storage = storage_match.group(1)
                        
                        key = (brand_name, model_name, storage)
                        if key in done_keys:
                            skip_count += 1
                            print(f"  [{model_idx}/{len(models)}] {model_name} -> 跳过")
                            continue
                        
                        price = click_choose_and_get_price(driver)
                        
                        record = {
                            'brand': brand_name,
                            'model': model_name,
                            'storage': storage,
                            'price(€)': price or '',
                        }
                        append_record_to_csv(record)
                        done_keys.add(key)
                        new_count += 1
                        brand_count += 1
                        
                        print(f"  [{model_idx}/{len(models)}] {model_name} -> {price or '-'}€")
                
                print(f"  本品牌新增 {brand_count} 条记录")
            
            except Exception as e:
                print(f"  处理品牌时出错: {e}")
                continue
    
    except Exception as e:
        print(f"\n爬取过程中出错: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        driver.quit()
        print(f"\n浏览器已关闭")
        print(f"本次新增: {new_count} 条 | 跳过: {skip_count} 条 | CSV总记录: {len(done_keys)} 条")


def export_to_excel():
    """将CSV转换为Excel（中文列名）"""
    if not os.path.exists(CSV_FILE):
        print("没有CSV数据可导出")
        return
    
    df = pd.read_csv(CSV_FILE, encoding="utf-8-sig")
    
    column_names = {
        'brand': '品牌',
        'model': '型号',
        'storage': '存储容量',
        'price(€)': '价格(€)',
    }
    df.rename(columns=column_names, inplace=True)
    
    df.to_excel(XLSX_FILE, index=False, engine='openpyxl')
    print(f"数据已导出到 {XLSX_FILE}，共 {len(df)} 条记录")


def main():
    """主函数"""
    print("=" * 50)
    print("MediaMarkt 手机价格爬虫")
    print("=" * 50)
    
    scrape_all_phones()
    export_to_excel()


if __name__ == "__main__":
    main()


# 后台运行，日志输出到文件
# nohup uv run python scripy/mobilePrice.py > scrape.log 2>&1 &

# 查看实时进度
# tail -f scrape.log