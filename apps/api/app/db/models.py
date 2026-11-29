from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

class Company(Base):
    __tablename__ = 'companies'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    normalized_name: Mapped[str] = mapped_column(String(255), index=True)
    domain: Mapped[str] = mapped_column(String(255), unique=True)
    industry: Mapped[str | None] = mapped_column(String(255), nullable=True)
    jobs: Mapped[list['Employment']] = relationship(back_populates='company')

class Person(Base):
    __tablename__ = 'people'
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(255))
    normalized_name: Mapped[str] = mapped_column(String(255), index=True)
    headline: Mapped[str | None] = mapped_column(String(255), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text(), nullable=True)
    jobs: Mapped[list['Employment']] = relationship(back_populates='person', cascade='all, delete-orphan')
    sources: Mapped[list['SourceObservation']] = relationship(back_populates='person', cascade='all, delete-orphan')

class Employment(Base):
    __tablename__ = 'employment_history'
    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey('people.id', ondelete='CASCADE'))
    company_id: Mapped[int] = mapped_column(ForeignKey('companies.id'))
    title: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20), default='unknown')
    person: Mapped[Person] = relationship(back_populates='jobs')
    company: Mapped[Company] = relationship(back_populates='jobs')

class SourceObservation(Base):
    __tablename__ = 'source_observations'
    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey('people.id', ondelete='CASCADE'))
    source_type: Mapped[str] = mapped_column(String(50))
    source_reference: Mapped[str] = mapped_column(String(1024))
    person: Mapped[Person] = relationship(back_populates='sources')
