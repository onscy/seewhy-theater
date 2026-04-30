from html2image import Html2Image
import time, os

hti = Html2Image(output_path='screenshots', size=(1920, 1080))

# 读取本地页面HTML
with open('page.html', 'r', encoding='utf-8') as f:
    html = f.read()

# 生成几张不同状态的截图
# 1. 主界面
hti.screenshot(html_str=html, save_as='01_main.png')
print("Saved: 01_main.png")

# 2. 模拟解析后的状态 - 在HTML中注入一些角色卡片
html_analysis = html.replace(
    '<div id="stakeholders">',
    '''<div id="stakeholders">
    <div class="layer-header core">核心角色</div>
    <div class="stakeholder-card">
        <div>
            <h4>项羽 <span class="layer-tag core">核心</span><span class="priority-1">P1</span></h4>
            <p>西楚霸王，宴请刘邦</p>
            <div class="meta">势力: 楚军 | 身份: 领袖</div>
            <div class="reason">核心利益相关方</div>
        </div>
        <button class="toggle-btn">已选中</button>
    </div>
    <div class="stakeholder-card">
        <div>
            <h4>刘邦 <span class="layer-tag core">核心</span><span class="priority-1">P1</span></h4>
            <p>汉王，赴宴项羽</p>
            <div class="meta">势力: 汉军 | 身份: 领袖</div>
            <div class="reason">核心利益相关方</div>
        </div>
        <button class="toggle-btn">已选中</button>
    </div>
    <div class="stakeholder-card">
        <div>
            <h4>范增 <span class="layer-tag core">核心</span><span class="priority-2">P2</span></h4>
            <p>项羽谋士，主张杀刘邦</p>
            <div class="meta">势力: 楚军 | 身份: 谋士</div>
            <div class="reason">关键决策者</div>
        </div>
        <button class="toggle-btn">已选中</button>
    </div>
    <div class="layer-header suggested">建议角色</div>
    <div class="stakeholder-card">
        <div>
            <h4>张良 <span class="layer-tag suggested">建议</span><span class="priority-3">P3</span></h4>
            <p>刘邦谋士，出谋划策</p>
            <div class="meta">势力: 汉军 | 身份: 谋士</div>
            <div class="reason">影响局势走向</div>
        </div>
        <button class="toggle-btn">已选中</button>
    </div>
    <div class="stakeholder-card">
        <div>
            <h4>项伯 <span class="layer-tag suggested">建议</span><span class="priority-3">P3</span></h4>
            <p>项羽叔父，暗中保护刘邦</p>
            <div class="meta">势力: 楚军 | 身份: 将领</div>
            <div class="reason">双面角色</div>
        </div>
        <button class="toggle-btn">已选中</button>
    </div>'''
)

hti.screenshot(html_str=html_analysis, save_as='02_analysis.png')
print("Saved: 02_analysis.png")

print("\nScreenshots saved to screenshots/")
