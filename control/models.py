
import os
from sqlalchemy import create_engine, Column, Integer, String, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from passlib.hash import bcrypt

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///data/control.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
Base = declarative_base()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, index=True)
    password_hash = Column(String)
    def set(self, pw: str):
        self.password_hash = bcrypt.hash(pw)
    def verify(self, pw: str) -> bool:
        return bcrypt.verify(pw, self.password_hash)

class Service(Base):
    __tablename__ = "services"
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True, index=True)
    algo = Column(String, default="weighted_round_robin")
    endpoints = relationship("ServiceEndpoint", back_populates="service")

class ServiceEndpoint(Base):
    __tablename__ = "service_endpoints"
    id = Column(Integer, primary_key=True)
    service_id = Column(Integer, ForeignKey("services.id"))
    url = Column(String)
    weight = Column(Integer, default=1)
    service = relationship("Service", back_populates="endpoints")

def init_db():
    os.makedirs("data", exist_ok=True)
    Base.metadata.create_all(engine)
