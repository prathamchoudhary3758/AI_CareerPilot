from backend.core.config import Settings
from backend.core.database import Base, SessionModel, UserModel, is_postgres_active


def test_postgres_url_normalization():
    s1 = Settings(database_url="postgres://user:pass@localhost:5432/mydb")
    assert s1.async_database_url == "postgresql+asyncpg://user:pass@localhost:5432/mydb"

    s2 = Settings(database_url="postgresql://user:pass@localhost:5432/mydb")
    assert s2.async_database_url == "postgresql+asyncpg://user:pass@localhost:5432/mydb"

    s3 = Settings(database_url="postgresql+asyncpg://user:pass@localhost:5432/mydb")
    assert s3.async_database_url == "postgresql+asyncpg://user:pass@localhost:5432/mydb"

    s_empty = Settings(database_url="")
    assert s_empty.async_database_url == ""

    s_neon = Settings(
        database_url="postgresql://neondb_owner:secret@ep-test.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    )
    assert s_neon.async_database_url == "postgresql+asyncpg://neondb_owner:secret@ep-test.us-east-2.aws.neon.tech/neondb?ssl=require"


def test_sqlalchemy_models_registered():
    table_names = set(Base.metadata.tables.keys())
    assert "users" in table_names
    assert "career_sessions" in table_names
    assert UserModel.__tablename__ == "users"
    assert SessionModel.__tablename__ == "career_sessions"
    assert is_postgres_active() is False
