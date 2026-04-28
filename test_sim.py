import urllib.request
import json

stakeholders = [
    {"name": "Trump", "faction": "USA", "title": "President", "stance": "Hardline", "interest": "America First", "reaction_priority": 1, "layer": "core"},
    {"name": "Netanyahu", "faction": "Israel", "title": "PM", "stance": "Hardline", "interest": "Security", "reaction_priority": 2, "layer": "core"}
]

params = {
    "scene": "Test scene",
    "stakeholders": json.dumps(stakeholders, ensure_ascii=False),
    "action": "start",
    "session_id": "test_debug"
}

query = "&".join([f"{k}={urllib.request.quote(v)}" for k, v in params.items()])
url = f"http://localhost:7865/api/simulate?{query}"
print(f"URL: {url[:100]}...")

try:
    resp = urllib.request.urlopen(url, timeout=120)
    for line in resp:
        try:
            if line.startswith(b"data: "):
                data = json.loads(line[6:])
                event_type = data.get("type")
                event_data = data.get("data", {})
                print(f"Event: {event_type} - {str(event_data)[:150]}")
        except Exception as e:
            print(f"Parse error: {e}, line: {line[:200]}")
except Exception as e:
    print(f"Error: {e}")
