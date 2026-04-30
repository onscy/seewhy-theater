from playwright.sync_api import sync_playwright
import time

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1920, 'height': 1080})
    
    # 截图主界面
    page.goto('http://127.0.0.1:7865')
    time.sleep(3)
    page.screenshot(path='screenshot_main.png', full_page=True)
    print("Main screenshot saved: screenshot_main.png")
    
    # 如果页面有输入框，填入示例场景
    try:
        # 尝试找到场景输入框并填入示例
        page.fill('textarea', '鸿门宴上，项羽宴请刘邦。范增主张趁机杀掉刘邦，项伯因与刘邦有旧交而暗中保护，张良为刘邦出谋划策。')
        time.sleep(1)
        
        # 点击解析按钮（如果有）
        buttons = page.query_selector_all('button')
        for btn in buttons:
            text = btn.inner_text()
            if '解析' in text or '分析' in text:
                btn.click()
                time.sleep(5)
                page.screenshot(path='screenshot_analysis.png', full_page=True)
                print("Analysis screenshot saved: screenshot_analysis.png")
                break
    except Exception as e:
        print(f"Interaction failed: {e}")
    
    browser.close()
    print("Done!")
