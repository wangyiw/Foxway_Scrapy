import os
import logging
from typing import Optional
from concurrent.futures import ThreadPoolExecutor

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None

ENV = os.getenv("ENV", "dev")

if load_dotenv is not None:
    try:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        env_file = os.path.join(base_dir, f".env.{ENV}")
        if os.path.exists(env_file):
            load_dotenv(env_file, override=True)
            print(f"[setting.py] 已加载环境配置: {env_file}")
        else:
            default_env_file = os.path.join(base_dir, ".env")
            if os.path.exists(default_env_file):
                load_dotenv(default_env_file, override=True)
                print(f"[setting.py] 已加载环境配置: {default_env_file}")
    except Exception as e:
        print(f"[setting.py] 加载环境配置失败: {e}")

class Settings:
 
    def __init__(self):
        self.ENV: str = ENV

        self.LOG_PATH: Optional[str] = os.getenv("LOG_PATH")
        self.LOG_COLORFUL: Optional[bool] = None

        self.LLM_URL: Optional[str] = os.getenv("LLM_URL")
        self.LLM_API_KEY: Optional[str] = os.getenv("LLM_API_KEY")
        self.GEMINI_API_KEY: Optional[str] = os.getenv("GEMINI_API_KEY")

        self.MYSQL_HOST: Optional[str] = os.getenv("MYSQL_HOST")
        self.MYSQL_PORT: Optional[int] = int(os.getenv("MYSQL_PORT")) if os.getenv("MYSQL_PORT") else None
        self.MYSQL_DATABASE: Optional[str] = os.getenv("MYSQL_DATABASE")
        self.MYSQL_USERNAME: Optional[str] = os.getenv("MYSQL_USERNAME")
        self.MYSQL_PASSWORD: Optional[str] = os.getenv("MYSQL_PASSWORD")

        self.DB_ECHO: bool = os.getenv("DB_ECHO", "false").lower() in ["1", "true", "yes"]
        self.DB_URL: Optional[str] = os.getenv("DB_URL")

        self.LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")


settings = Settings()

# 创建线程池执行器，全局只需要一个
executor = ThreadPoolExecutor(max_workers=5)

logging.basicConfig(level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO))
logger = logging.getLogger(__name__)
logger.info(f"当前环境ENV 变量->>>>>>>> {ENV} <<<<<<")
if settings.LLM_URL:
    logger.info(f"[setting.py] LLM_URL: {settings.LLM_URL}")
    logger.info(f"[setting.py] LLM_API_KEY: {'*' * 20 if settings.LLM_API_KEY else 'None'}")
else:
    logger.info(f"[setting.py] LLM_URL 未配置，将使用 Gemini 模型")
