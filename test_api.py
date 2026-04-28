import requests
import json

with open(r'C:\Users\38888\.openclaw\openclaw.json', 'r', encoding='utf-8') as f:
    cfg = json.load(f)
kimi = cfg.get('models', {}).get('providers', {}).get('kimi-coding', {})
api_key = kimi.get('apiKey', '')

system = '''You are Donald Trump. Respond in strict JSON format.'''

user = '''Analyze the Iran-Israel conflict from your perspective as US President. The situation is critical.'''

print(f'Testing with short prompt...')
try:
    resp = requests.post(
        'https://api.kimi.com/coding/v1/messages',
        headers={
            'x-api-key': api_key,
            'Content-Type': 'application/json',
            'anthropic-version': '2023-06-01'
        },
        json={
            'model': 'kimi-code-2.6',
            'max_tokens': 2000,
            'temperature': 0.88,
            'system': system,
            'messages': [{'role': 'user', 'content': user}]
        },
        timeout=90
    )
    print(f'Status: {resp.status_code}')
    if resp.status_code != 200:
        print(f'Error: {resp.text[:1000]}')
    else:
        data = resp.json()
        print(f'Success! Content length: {len(data["content"][0]["text"])}')
except Exception as e:
    print(f'Exception: {e}')

# Now test with a VERY long prompt
print()
print('Testing with long prompt...')

long_system = 'A' * 50000  # 50KB of text
long_user = 'B' * 50000

try:
    resp = requests.post(
        'https://api.kimi.com/coding/v1/messages',
        headers={
            'x-api-key': api_key,
            'Content-Type': 'application/json',
            'anthropic-version': '2023-06-01'
        },
        json={
            'model': 'kimi-code-2.6',
            'max_tokens': 2000,
            'temperature': 0.88,
            'system': long_system,
            'messages': [{'role': 'user', 'content': long_user}]
        },
        timeout=90
    )
    print(f'Long prompt Status: {resp.status_code}')
    if resp.status_code != 200:
        print(f'Long prompt Error: {resp.text[:1000]}')
except Exception as e:
    print(f'Long prompt Exception: {e}')
