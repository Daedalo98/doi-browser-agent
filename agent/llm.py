import requests
from typing import Optional, List
from .logger import warn

class LocalLLM:
    """
    Wrapper minimale per un LLM locale:
    - Ollama: POST /api/generate
    - llama.cpp server: POST /completion
    """
    def __init__(self, backend: str, base_url: str, model: Optional[str] = None, timeout: int = 8):
        self.backend = backend
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def complete(self, prompt: str, max_tokens: int = 128) -> str:
        try:
            if self.backend == "ollama":
                r = requests.post(
                    f"{self.base_url}/api/generate",
                    json={"model": self.model or "llama3.1:8b", "prompt": prompt, "stream": False},
                    timeout=self.timeout
                )
                r.raise_for_status()
                return (r.json().get("response") or "").strip()
            elif self.backend == "llamacpp":
                r = requests.post(
                    f"{self.base_url}/completion",
                    json={"prompt": prompt, "n_predict": max_tokens, "temperature": 0.2, "stop": ["</s>"]},
                    timeout=self.timeout
                )
                r.raise_for_status()
                return (r.json().get("content") or "").strip()
        except Exception as e:
            warn(f"LLM error: {e}")
        return ""
