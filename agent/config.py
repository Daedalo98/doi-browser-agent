import os
from dataclasses import dataclass
from dotenv import load_dotenv

@dataclass
class Settings:
    target_site_url: str
    download_dir: str
    # Timing
    pdf_detect_timeout_ms: int
    between_doi_ms: int
    # Navigation
    nav_on_fail: str  # back | reopen | none
    # Errors
    error_refresh_retries: int
    error_refresh_wait_ms: int
    auto_recover_limit: int
    # CAPTCHA
    captcha_wait_max_ms: int
    captcha_check_interval_ms: int
    repick_if_input_missing: bool
    # LLM (consistency)
    llm_enabled: bool
    llm_backend: str
    ollama_base_url: str
    ollama_model: str
    llamacpp_base_url: str

def _env_bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None: return default
    return str(v).strip().lower() in {"1","true","yes","y","on"}

def load_settings() -> Settings:
    load_dotenv()
    return Settings(
        target_site_url=os.getenv("TARGET_SITE_URL", "https://example.com/doi-lookup"),
        download_dir=os.getenv("DOWNLOAD_DIR", "data/output/downloads"),
        pdf_detect_timeout_ms=int(os.getenv("PDF_DETECT_TIMEOUT_MS", "6000")),
        between_doi_ms=int(os.getenv("BETWEEN_DOI_MS", "300")),
        nav_on_fail=os.getenv("NAV_ON_FAIL", "back").lower(),
        error_refresh_retries=int(os.getenv("ERROR_REFRESH_RETRIES", "8")),
        error_refresh_wait_ms=int(os.getenv("ERROR_REFRESH_WAIT_MS", "600")),
        auto_recover_limit=int(os.getenv("AUTO_RECOVER_LIMIT", "10")),
        captcha_wait_max_ms=int(os.getenv("CAPTCHA_WAIT_MAX_MS", "60000")),
        captcha_check_interval_ms=int(os.getenv("CAPTCHA_CHECK_INTERVAL_MS", "600")),
        repick_if_input_missing=_env_bool("REPICK_IF_INPUT_MISSING", True),
        llm_enabled=_env_bool("LLM_ENABLED", True),
        llm_backend=os.getenv("LLM_BACKEND", "ollama"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        ollama_model=os.getenv("OLLAMA_MODEL", "llama3.1:8b"),
        llamacpp_base_url=os.getenv("LLAMACPP_BASE_URL", "http://localhost:8080"),
    )
