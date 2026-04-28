import requests
import re

url = 'https://www.bing.com/search?q=%E9%B8%BF%E9%97%A8%E5%AE%B4+%E9%A1%B9%E7%BE%BD+%E5%88%98%E9%82%A6'
headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
r = requests.get(url, headers=headers, timeout=15)
print('Status:', r.status_code)

html = r.text
# 查找结果块的结构
blocks = re.findall(r'<li class="b_algo"(.{500})', html)
print('Found b_algo blocks:', len(blocks))

if not blocks:
    # 尝试其他格式
    blocks = re.findall(r'<div class="b_algo"(.{500})', html)
    print('Found div b_algo blocks:', len(blocks))

if blocks:
    print('First block snippet:')
    print(blocks[0][:500])
    
# 保存 HTML 用于分析
with open('bing_test.html', 'w', encoding='utf-8') as f:
    f.write(html)
print('HTML saved to bing_test.html')
