from app.core.config import settings
print("Platform:", __import__("sys").platform)
print("DB URL:", settings.database_url)
print("Redis:", settings.redis_url)
