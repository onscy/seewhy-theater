from playwright.sync_api import sync_playwright
import time, os, json

BASE = 'http://127.0.0.1:7865'
OUTDIR = 'screenshots'
os.makedirs(OUTDIR, exist_ok=True)

def screenshot(page, name, wait=2):
    time.sleep(wait)
    path = os.path.join(OUTDIR, f'{name}.png')
    page.screenshot(path=path, full_page=False)
    print(f'Saved: {path}')
    return path

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1920, 'height': 1080})
    
    # 1. 主界面
    page.goto(BASE)
    screenshot(page, '01_main')
    
    # 2. 填入场景并解析
    try:
        textarea = page.locator('textarea').first
        textarea.fill('鸿门宴上，项羽宴请刘邦。范增主张趁机杀掉刘邦，项伯因与刘邦有旧交而暗中保护，张良为刘邦出谋划策。')
        time.sleep(1)
        
        # 找解析按钮
        buttons = page.locator('button').all()
        for btn in buttons:
            text = btn.inner_text()
            if '解析' in text or '分析' in text or '推断' in text:
                btn.click()
                break
        
        # 等待解析完成（角色卡片出现）
        page.wait_for_selector('.agent-card, .role-card, [class*="agent"], [class*="role"]', timeout=15000)
        screenshot(page, '02_analysis')
        
        # 3. 点击开始推演（如果有这个按钮）
        buttons = page.locator('button').all()
        for btn in buttons:
            text = btn.inner_text()
            if '推演' in text or '开始' in text or '确认' in text:
                btn.click()
                break
        
        # 等待推演结果出现
        page.wait_for_selector('.message, .chat, .dialogue, [class*="message"], [class*="chat"]', timeout=20000)
        screenshot(page, '03_dialogue')
        
        # 4. 推演图/可视化区域
        try:
            page.wait_for_selector('svg, canvas, [class*="diagram"], [class*="graph"], [class*="map"]', timeout=10000)
            screenshot(page, '04_diagram')
        except:
            # 如果没有专门的图，截当前页面
            screenshot(page, '04_diagram_fallback')
        
    except Exception as e:
        print(f'Interaction error: {e}')
        screenshot(page, '02_error_fallback')
    
    browser.close()
    print(f'\nAll screenshots saved to {OUTDIR}/')
