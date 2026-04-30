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
    screenshot(page, '01_main', wait=3)
    
    # 2. 填入场景并解析
    try:
        textarea = page.locator('textarea').first
        textarea.fill('鸿门宴上，项羽宴请刘邦。范增主张趁机杀掉刘邦，项伯因与刘邦有旧交而暗中保护，张良为刘邦出谋划策。')
        time.sleep(1)
        
        # 找"解析场景"按钮 - 根据HTML结构，按钮有class "btn"
        page.locator('button:has-text("解析")').click()
        
        # 等待角色卡片出现 - 使用正确的class名
        page.wait_for_selector('.stakeholder-card', timeout=30000)
        screenshot(page, '02_analysis', wait=2)
        
        # 3. 点击"确认并开始推演"按钮
        page.locator('button:has-text("推演")').click()
        
        # 等待推演结果出现 - 等待对话消息或推演图
        page.wait_for_selector('.message-item, .chat-message, .dialogue-item, #theater-map, .mermaid', timeout=30000)
        screenshot(page, '03_dialogue', wait=3)
        
        # 4. 推演图/可视化区域
        try:
            # 等待mermaid图或SVG
            page.wait_for_selector('svg, .mermaid, #theater-map, [class*="diagram"]', timeout=15000)
            screenshot(page, '04_diagram', wait=2)
        except:
            screenshot(page, '04_current_state', wait=2)
        
    except Exception as e:
        print(f'Interaction error: {e}')
        screenshot(page, '02_error_fallback', wait=2)
    
    browser.close()
    print(f'\nAll screenshots saved to {OUTDIR}/')
