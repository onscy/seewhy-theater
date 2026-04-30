import os
import re

os.chdir(r'C:\Users\38888\.openclaw\workspace\su-theater-v4')

# Read app.py
with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Check for old embedded HTML
match = re.search(r'HTML_PAGE = r"""', content)
print('Old embedded HTML found:', bool(match))

# Check for dynamic read
match = re.search(r'with open\(.*?page\.html.*?\) as f:\s*\n\s*HTML_PAGE = f\.read\(\)', content, re.DOTALL)
print('Dynamic read found:', bool(match))

# Check page.html
with open('page.html', 'r', encoding='utf-8') as f:
    page = f.read()
match = re.search(r'<title>(.*?)</title>', page)
if match:
    print('page.html title:', match.group(1))

# Count lines
lines = content.split('\n')
print('app.py total lines:', len(lines))
