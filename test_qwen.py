import json
import urllib.request

print("Connecting to Qwen3.5...")

data = {
    "model": "qwen3.5:4b",
    "messages": [
        {"role": "user", "content": "Hello! Introduce yourself naturally."}
    ],
    "stream": False
}

request = urllib.request.Request(
    "http://localhost:11434/api/chat",
    data=json.dumps(data).encode("utf-8"),
    headers={"Content-Type": "application/json"}
)

try:
    with urllib.request.urlopen(request, timeout=180) as response:
        result = json.loads(response.read())
    print("\nQwen3.5 says:")
    print(result["message"]["content"])
except Exception as error:
    print("ERROR:", error)
