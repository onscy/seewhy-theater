import requests, re

url = 'https://lite.duckduckgo.com/lite/?q=%E9%B8%BF%E9%97%A8%E5%AE%B4+%E5%8E%86%E5%8F%B2'
headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
r = requests.get(url, headers=headers, timeout=15)
print('Status:', r.status_code)
print('Length:', len(r.text))

# 提取结果标题
results = re.findall(r'<a[^>]*class="result-link"[^>]*>([^<]+)</a>', r.text)
print('Found results:', len(results))
for res in results[:3]:
    print('  -', res)
