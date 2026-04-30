import os
import subprocess

# Kill all python processes
result = subprocess.run(['wmic', 'process', 'where', 'name="python.exe"', 'delete'], 
                       capture_output=True, text=True)
print(result.stdout)
print(result.stderr)
