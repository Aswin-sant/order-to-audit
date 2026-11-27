import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Item, User
from app.seed import seed


@pytest.fixture()
def db():
    """Fresh in-memory database, seeded with the PDF master data, for every test."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    seed(session)
    yield session
    session.close()


@pytest.fixture()
def items(db):
    return {i.code: i for i in db.scalars(select(Item))}


@pytest.fixture()
def users(db):
    return {u.username: u for u in db.scalars(select(User))}
