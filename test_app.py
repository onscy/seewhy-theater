#!/usr/bin/env python3
# test_app.py - Test what app.py returns

import os
import sys

os.chdir(r'C:\Users\38888\.openclaw\workspace\su-theater-v4')
sys.path.insert(0, r'C:\Users\38888\.openclaw\workspace\su-theater-v4')

# Read app.py
with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Check HTML_PAGE assignment
import re
match = re.search(r"with open\(.*?page.html.*?\) as f:\s*\n\s*HTML_PAGE = f\.read\(\)", content, re.DOTALL)
print('Dynamic read found:', bool(match))

# Check if old embedded HTML exists
match = re.search(r'HTML_PAGE = r"""', content)
print('Old embedded found:', bool(match))

# Check title in page.html
with open('page.html', 'r', encoding='utf-8') as f:
    page_content = f.read()
    
match = re.search(r'<title>(.*?)</title>', page_content)
if match:
    print('page.html title:', match.group(1))
    
# Now import the module and check
import importlib.util
spec = importlib.util.spec_from_file_location("app", "app.py")
app_module = importlib.util.module_from_spec(spec)

# We need to mock some imports
import flask
app_module.app = flask.Flask(__name__)

# Read the module
with open('app.py', 'r', encoding='utf-8') as f:
    source = f.read()
    
# Check the HTML_PAGE variable value
match = re.search(r'<title>(.*?)</title>', app_module.HTML_PAGE)
if match:
    print('HTML_PAGE title:', match.group(1))
else:
    print('Could not find title in HTML_PAGE')
    print('HTML_PAGE length:', len(app_module.HTML_PAGE))
    print('HTML_PAGE first 200 chars:', app_module.HTML_PAGE[:200])
