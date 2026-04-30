#!/usr/bin/env python3
# kill_python.py - Kill all python processes running app.py

import os
import subprocess

# Find and kill python processes
result = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq python.exe', '/FO', 'CSV'], 
                       capture_output=True, text=True)

for line in result.stdout.strip().split('\n')[1:]:
    parts = line.split('","')
    if len(parts) >= 2:
        pid = parts[1].strip('"')
        try:
            os.kill(int(pid), 9)
            print(f"Killed PID {pid}")
        except:
            pass

print("Done")
