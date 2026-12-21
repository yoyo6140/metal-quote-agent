from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # 設定從環境變數讀取(也支援 backend 目錄下的 dotenv 檔)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://mqa:mqa@localhost:5455/mqa"
    # 注意:這個預設值只給本機開發用,程式碼公開後任何人都看得到。
    # 正式環境一定要在 .env 另外設定 JWT_SECRET(至少 32 字元的隨機字串),否則別人可以偽造登入 token。
    jwt_secret: str = "dev-only-secret-change-me-in-production-0000"
    jwt_hours: int = 12
    cors_origins: str = "http://localhost:5173"
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    timezone: str = "Asia/Taipei"
    google_api_key: str = ""  # AI 助理(Gemini);留空則 /api/chat 回 503
    chat_model: str = ""  # 留空用 gemini-3.5-flash-lite
    chat_daily_limit: int = 50  # 每人每天可傳幾則 AI 訊息;0 = 不限制


settings = Settings()
