import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    PROJECT_NAME: str = "Nivesh Backend"
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")
    SUPABASE_SERVICE_KEY: str = os.getenv("SUPABASE_SERVICE_KEY", "")
    UPSTASH_REDIS_URL: str = os.getenv("UPSTASH_REDIS_URL", "")
    UPSTASH_REDIS_TOKEN: str = os.getenv("UPSTASH_REDIS_TOKEN", "")
    GEMINI_API_KEYS: str = os.getenv("GEMINI_API_KEYS", os.getenv("GEMINI_API_KEY", ""))
    FRONTEND_URL: str = os.getenv("FRONTEND_URL", "http://localhost:3000")
    ENV: str = os.getenv("ENV", "development")
    AC_API_KEY: str = os.getenv("AC_API_KEY", "")
    AC_API_BASE_URL: str = os.getenv("AC_API_BASE_URL", "")
    ALERTS_TELEGRAM_BOT_TOKEN: str = os.getenv("ALERTS_TELEGRAM_BOT_TOKEN", "").strip()
    ALERTS_TELEGRAM_CHAT_ID: str = os.getenv("ALERTS_TELEGRAM_CHAT_ID", "").strip()
    PORTFOLIO_TICKERS: str = os.getenv("PORTFOLIO_TICKERS", "")

settings = Settings()
