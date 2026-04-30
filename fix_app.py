#!/usr/bin/env python3
# fix_app.py - 删除 app.py 中嵌入的旧 HTML_PAGE

import os

app_path = r"C:\Users\38888\.openclaw\workspace\su-theater-v4\app.py"

with open(app_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

# 找到 "# ==================== 前端 HTML ====================" 的行号
marker = "# ==================== 前端 HTML ====================\n"
start_idx = None
for i, line in enumerate(lines):
    if line == marker:
        start_idx = i
        break

if start_idx is not None:
    # 保留 marker 之前的所有内容
    new_lines = lines[:start_idx]
    
    # 写入文件
    with open(app_path, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)
    
    print(f"Deleted embedded HTML_PAGE (lines {start_idx+1} to {len(lines)})")
    print(f"File now has {len(new_lines)} lines")
else:
    print("Marker not found!")
