from html2image import Html2Image
import time

hti = Html2Image(output_path='.', size=(1920, 1080))

# 读取本地页面
with open('page.html', 'r', encoding='utf-8') as f:
    html_content = f.read()

# 截图
hti.screenshot(html_str=html_content, save_as='screenshot_main.png')
print("Screenshot saved: screenshot_main.png")
