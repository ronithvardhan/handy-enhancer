import requests

OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL   = "gemma3:4b"

def is_ollama_running() -> bool:
    try:
        r = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=3)
        return r.status_code == 200
    except requests.ConnectionError:
        return False

def enhance_prompt(raw_text: str, system_prompt: str, model: str = DEFAULT_MODEL) -> str:
    try:
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": raw_text}
            ],
            "stream": False,
            "options": {
                "temperature": 0.2,
                "num_predict": 300,
            }
        }
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/chat",
            json=payload,
            timeout=30
        )
        response.raise_for_status()
        return response.json()["message"]["content"].strip()

    except requests.Timeout:
        print("[WARN] Ollama timed out — returning original text.")
        return raw_text
    except requests.ConnectionError:
        print("[ERROR] Ollama not running. Launch: `ollama serve`")
        return raw_text
    except Exception as e:
        print(f"[ERROR] {e}")
        return raw_text
