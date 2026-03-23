"""调试脚本：保存standard-trade-in主页HTML，点击Apple品牌后保存型号选择页面HTML"""
import os

output_dir = os.path.dirname(os.path.abspath(__file__))
log_file = os.path.join(output_dir, "debug_output.txt")
log_lines = []

def log(msg):
    print(msg, flush=True)
    log_lines.append(str(msg))

def save_log():
    with open(log_file, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines))

try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.common.by import By
    import time

    url = "https://vendermovil.mediamarkt.es/standard-trade-in/"

    chrome_options = Options()
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")

    driver = webdriver.Chrome(options=chrome_options)

    try:
        # 步骤1: 保存主页HTML
        log(f"访问 {url}")
        driver.get(url)
        time.sleep(5)
        log(f"当前URL: {driver.current_url}")
        
        html1 = os.path.join(output_dir, "debug_main.html")
        with open(html1, "w", encoding="utf-8") as f:
            f.write(driver.page_source)
        log(f"主页已保存到 {html1}")
        
        # 步骤2: 查找所有card元素并打印
        cards = driver.find_elements(By.CSS_SELECTOR, ".card")
        log(f"\n.card元素数量: {len(cards)}")
        for i, c in enumerate(cards[:20]):
            text = c.text.strip().replace("\n", " | ")[:80]
            href = c.get_attribute("href") or ""
            tag = c.tag_name
            cls = c.get_attribute("class") or ""
            log(f"  [{i}] <{tag}> class='{cls}' href='{href}' text='{text}'")
        
        # 步骤3: 查找含有品牌名的可点击元素
        log("\n查找含Apple文字的元素:")
        apple_elems = driver.find_elements(By.XPATH, "//*[normalize-space(text())='Apple']")
        for i, e in enumerate(apple_elems[:10]):
            tag = e.tag_name
            cls = e.get_attribute("class") or ""
            parent_tag = e.find_element(By.XPATH, "..").tag_name
            parent_cls = e.find_element(By.XPATH, "..").get_attribute("class") or ""
            log(f"  [{i}] <{tag} class='{cls}'> parent=<{parent_tag} class='{parent_cls}'>")
        
        # 步骤4: 点击第一个Apple元素
        if apple_elems:
            log("\n点击Apple元素...")
            elem = apple_elems[0]
            # 尝试点击父元素（卡片）
            parent = elem.find_element(By.XPATH, "./ancestor::a | ./ancestor::div[contains(@class,'card')]")
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", parent)
            time.sleep(1)
            driver.execute_script("arguments[0].click();", parent)
            time.sleep(5)
            
            log(f"点击后URL: {driver.current_url}")
            
            # 保存点击后的页面
            html2 = os.path.join(output_dir, "debug_after_click.html")
            with open(html2, "w", encoding="utf-8") as f:
                f.write(driver.page_source)
            log(f"点击后页面已保存到 {html2}")
            
            # 检查select
            selects = driver.find_elements(By.TAG_NAME, "select")
            log(f"select数量: {len(selects)}")
            for i, s in enumerate(selects):
                opts = s.find_elements(By.TAG_NAME, "option")
                log(f"  select[{i}]: id={s.get_attribute('id')}, {len(opts)}个选项")
                for j, o in enumerate(opts[:5]):
                    log(f"    [{j}] value={o.get_attribute('value')}, text={o.text}")
                if len(opts) > 5:
                    log(f"    ... 共{len(opts)}个")
            
            # 检查iframe
            iframes = driver.find_elements(By.TAG_NAME, "iframe")
            log(f"iframe数量: {len(iframes)}")
            for i, iframe in enumerate(iframes):
                src = iframe.get_attribute("src") or ""
                log(f"  iframe[{i}]: src={src[:120]}")
                try:
                    driver.switch_to.frame(iframe)
                    inner_selects = driver.find_elements(By.TAG_NAME, "select")
                    log(f"    iframe内select: {len(inner_selects)}")
                    for j, s in enumerate(inner_selects):
                        opts = s.find_elements(By.TAG_NAME, "option")
                        log(f"      select[{j}]: {len(opts)}个选项")
                        for k, o in enumerate(opts[:5]):
                            log(f"        [{k}] value={o.get_attribute('value')}, text={o.text}")
                    driver.switch_to.default_content()
                except:
                    driver.switch_to.default_content()
        else:
            log("未找到Apple文字元素")

    finally:
        driver.quit()
        log("浏览器已关闭")

except Exception as e:
    log(f"错误: {e}")
    import traceback
    log(traceback.format_exc())

save_log()
log(f"日志已保存到 {log_file}")
