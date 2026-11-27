import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    # Read-only SQL Server login, e.g. the queryreader user created below
    sql_connection_string: str = os.getenv("SQL_CONNECTION_STRING", "")
    query_timeout_s: int = int(os.getenv("QUERY_TIMEOUT_S", "15"))
    max_rows: int = int(os.getenv("MAX_ROWS", "500"))


settings = Settings()
