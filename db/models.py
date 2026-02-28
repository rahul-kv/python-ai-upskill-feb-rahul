import uuid
from sqlalchemy import Column, Integer, Date, Float, CheckConstraint, String, UUID, ForeignKey
from db.session import Base
from sqlalchemy.orm import relationship
class Record(Base):
    __tablename__ = "records"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, nullable=False)
    hb = Column(Float, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    user = relationship("User", back_populates="records")

    __table_args__ = (
        CheckConstraint("hb > 0", name="check_hb_positive"),
    )

class User(Base):
    __tablename__ = "users"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String)

    records = relationship("Record", back_populates="user")