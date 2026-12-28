import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

"""
Database models using SQLAlchemy 2.0.
Tables: Users, Books, BookLoans, Lockers, LockerLotteryPeriods, LockerApplications, Pamphlets,
        SportsSessions, SportsRegistrations.
"""
from datetime import datetime, timezone
from typing import Optional, List
from sqlalchemy import (
    BigInteger, Integer, String, Text, Boolean, DateTime,
    ForeignKey, func, select
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, synonym
from config import settings
from database.db import Base

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True) # Telegram User ID
    username: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    full_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    student_id: Mapped[Optional[str]] = mapped_column(String(50), unique=True, index=True, nullable=True)
    entrance_year: Mapped[Optional[str]] = mapped_column(String(10), nullable=True, index=True) # e.g. "401", "402", "403"
    card_photo_file_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(50), default="pending") # pending, approved, rejected
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    has_unreturned_book: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    telegram_id = synonym("id")

    # Relationships
    loans: Mapped[List["BookLoan"]] = relationship("BookLoan", back_populates="user", cascade="all, delete-orphan")
    locker_applications: Mapped[List["LockerApplication"]] = relationship(
        "LockerApplication",
        back_populates="user",
        foreign_keys="LockerApplication.user_id_1",
        cascade="all, delete-orphan"
    )
    sports_registrations: Mapped[List["SportsRegistration"]] = relationship(
        "SportsRegistration",
        back_populates="user",
        cascade="all, delete-orphan"
    )

    @property
    def calc_entrance_year(self) -> str:
        if self.entrance_year:
            return self.entrance_year
        if self.student_id and len(self.student_id) >= 3:
            return self.student_id[:3]
        return ""

    def __repr__(self) -> str:
        return f"<User id={self.id} student_id={self.student_id} verified={self.is_verified}>"


class Book(Base):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    author: Mapped[str] = mapped_column(String(255), nullable=False)
    volume: Mapped[str] = mapped_column(String(50), default="۱")
    edition: Mapped[str] = mapped_column(String(50), default="اول")
    category: Mapped[str] = mapped_column(String(100), nullable=False, index=True) # bme_general, bme_bioelectric, math, physics, islamic, general
    course_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    total_quantity: Mapped[int] = mapped_column(Integer, default=1)
    available_quantity: Mapped[int] = mapped_column(Integer, default=1)
    has_digital: Mapped[bool] = mapped_column(Boolean, default=False)
    digital_file_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    digital_message_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_donated: Mapped[bool] = mapped_column(Boolean, default=False)
    donated_by: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    is_borrowable: Mapped[bool] = mapped_column(Boolean, default=True) # Admin toggle for loan availability
    is_active_for_loan = synonym("is_borrowable") # Backward compatibility
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    loans: Mapped[List["BookLoan"]] = relationship("BookLoan", back_populates="book", cascade="all, delete-orphan")

    @property
    def is_available(self) -> bool:
        return (self.available_quantity or 0) > 0

    def __repr__(self) -> str:
        return f"<Book id={self.id} title={self.title} available={self.available_quantity}>"


class BookLoan(Base):
    __tablename__ = "book_loans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[int] = mapped_column(Integer, ForeignKey("books.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    loan_type: Mapped[str] = mapped_column(String(20), default="physical") # physical, digital
    # Statuses: 'requested' (or 'frozen'), 'handed_over' (or 'borrowed'), 'returned', 'cancelled', 'expired_cancelled'
    status: Mapped[str] = mapped_column(String(50), default="requested")
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    freeze_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True) # 72 hours
    pickup_date: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    borrowed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    loan_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    due_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    handover_confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    returned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_settled: Mapped[bool] = mapped_column(Boolean, default=False)

    book: Mapped["Book"] = relationship("Book", back_populates="loans")
    user: Mapped["User"] = relationship("User", back_populates="loans")

    def __repr__(self) -> str:
        return f"<BookLoan id={self.id} user={self.user_id} book={self.book_id} status={self.status}>"


class Locker(Base):
    __tablename__ = "lockers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    locker_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(150), default="-")
    status: Mapped[str] = mapped_column(String(50), default="available") # available, allocated, disabled, maintenance
    allocated_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    allocated_partner_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    capacity: Mapped[int] = mapped_column(Integer, default=1) # 1 for single, 2 for shared/double
    is_in_lottery: Mapped[bool] = mapped_column(Boolean, default=True) # True = enters lottery draw
    key_settled: Mapped[bool] = mapped_column(Boolean, default=True) # True = key returned/no active debt
    previous_owner_info: Mapped[Optional[str]] = mapped_column(Text, nullable=True) # Former resident info
    current_owner_info: Mapped[Optional[str]] = mapped_column(String(300), nullable=True) # Current resident info
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    allocated_user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[allocated_user_id])
    allocated_partner: Mapped[Optional["User"]] = relationship("User", foreign_keys=[allocated_partner_user_id])
    applications: Mapped[List["LockerApplication"]] = relationship(
        "LockerApplication",
        back_populates="locker",
        foreign_keys="LockerApplication.allocated_locker_id"
    )

    @property
    def owner1_name(self) -> Optional[str]:
        if self.allocated_user and self.allocated_user.full_name:
            return self.allocated_user.full_name
        if self.current_owner_info:
            first_part = self.current_owner_info.split(" و ")[0] if " و " in self.current_owner_info else self.current_owner_info
            if "(" in first_part:
                return first_part.split("(")[0].strip()
            return first_part.strip()
        return None

    @property
    def owner1_student_id(self) -> Optional[str]:
        if self.allocated_user and self.allocated_user.student_id:
            return self.allocated_user.student_id
        if self.current_owner_info:
            first_part = self.current_owner_info.split(" و ")[0] if " و " in self.current_owner_info else self.current_owner_info
            if "(" in first_part and ")" in first_part:
                return first_part.split("(")[1].split(")")[0].strip()
        return None

    @property
    def owner2_name(self) -> Optional[str]:
        if self.allocated_partner and self.allocated_partner.full_name:
            return self.allocated_partner.full_name
        if self.current_owner_info and " و " in self.current_owner_info:
            second_part = self.current_owner_info.split(" و ")[1]
            if "(" in second_part:
                return second_part.split("(")[0].strip()
            return second_part.strip()
        return None

    @property
    def owner2_student_id(self) -> Optional[str]:
        if self.allocated_partner and self.allocated_partner.student_id:
            return self.allocated_partner.student_id
        if self.current_owner_info and " و " in self.current_owner_info:
            second_part = self.current_owner_info.split(" و ")[1]
            if "(" in second_part and ")" in second_part:
                return second_part.split("(")[1].split(")")[0].strip()
        return None

    @property
    def floor(self) -> str:
        loc = self.location or ""
        if "دوم" in loc or (self.locker_number and str(self.locker_number).startswith("2")):
            return "دوم"
        if "اول" in loc or (self.locker_number and str(self.locker_number).startswith("1")):
            return "اول"
        return "همکف/نامشخص"

    def __repr__(self) -> str:
        return f"<Locker number={self.locker_number} status={self.status}>"


class LockerLotteryPeriod(Base):
    __tablename__ = "locker_lottery_periods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    target_locker_count: Mapped[int] = mapped_column(Integer, default=50) # Count of lockers to draw
    allowed_entrance_years: Mapped[Optional[str]] = mapped_column(String(100), default="", nullable=True) # e.g. "401,402,403"
    cost: Mapped[str] = mapped_column(String(100), default="۲۳۰,۰۰۰ تومان")
    cost_amount: Mapped[str] = mapped_column(String(100), default="۲۳۰,۰۰۰ تومان")
    card_number: Mapped[str] = mapped_column(String(100), default=lambda: settings.PAYMENT_CARD_NUMBER)
    card_holder: Mapped[str] = mapped_column(String(150), default=lambda: settings.PAYMENT_CARD_OWNER)
    deadline_hours: Mapped[int] = mapped_column(Integer, default=48)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    applications: Mapped[List["LockerApplication"]] = relationship("LockerApplication", back_populates="lottery", cascade="all, delete-orphan")

    def is_year_allowed(self, year: str) -> bool:
        if not self.allowed_entrance_years or not self.allowed_entrance_years.strip():
            return True
        allowed = [y.strip() for y in self.allowed_entrance_years.replace("،", ",").split(",") if y.strip()]
        return str(year).strip() in allowed


class LockerApplication(Base):
    __tablename__ = "locker_applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lottery_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("locker_lottery_periods.id", ondelete="CASCADE"), nullable=True)
    user_id_1: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    user_id_2: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_pair: Mapped[bool] = mapped_column(Boolean, default=False)
    partner_student_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    partner_full_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    weight: Mapped[int] = mapped_column(Integer, default=1) # 1 for single, 2 for pair
    # Statuses: 'applied', 'pending', 'winner_pending_payment', 'winner', 'payment_submitted', 'payment_pending', 'key_delivered', 'allocated', 'reserve', 'rejected', 'settlement_requested', 'settled', 'lost', 'cancelled', 'deleted'
    status: Mapped[str] = mapped_column(String(50), default="applied")
    reserve_rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    lottery_rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    receipt_file_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    settlement_time_notice: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    allocated_locker_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("lockers.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Aliases for backward compatibility
    user_id = synonym("user_id_1")
    partner_user_id = synonym("user_id_2")
    receipt_photo_file_id = synonym("receipt_file_id")
    locker_id = synonym("allocated_locker_id")

    user: Mapped["User"] = relationship("User", foreign_keys=[user_id_1], back_populates="locker_applications")
    partner_user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[user_id_2])
    lottery: Mapped[Optional["LockerLotteryPeriod"]] = relationship("LockerLotteryPeriod", back_populates="applications")
    locker: Mapped[Optional["Locker"]] = relationship("Locker", back_populates="applications", foreign_keys=[allocated_locker_id])

    def __repr__(self) -> str:
        return f"<LockerApp id={self.id} user1={self.user_id_1} user2={self.user_id_2} status={self.status} weight={self.weight}>"


class Pamphlet(Base):
    __tablename__ = "pamphlets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    professor_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    course_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    storage_channel_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_message_id: Mapped[int] = mapped_column(Integer, nullable=False)
    file_id: Mapped[str] = mapped_column(String(255), nullable=False)
    file_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"<Pamphlet id={self.id} professor={self.professor_name} course={self.course_name} title={self.title}>"


class SportsSession(Base):
    __tablename__ = "sports_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    capacity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True) # None for unlimited
    reserve_capacity: Mapped[int] = mapped_column(Integer, default=0)
    cost: Mapped[int] = mapped_column(BigInteger, default=0) # in Tomans (0 = free)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    registrations: Mapped[List["SportsRegistration"]] = relationship(
        "SportsRegistration",
        back_populates="session",
        cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<SportsSession id={self.id} title={self.title} active={self.is_active}>"


class SportsRegistration(Base):
    __tablename__ = "sports_registrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey("sports_sessions.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # Statuses: 'applied', 'selected_pending_payment', 'payment_submitted', 'finalized', 'rejected'
    status: Mapped[str] = mapped_column(String(50), default="applied")
    receipt_file_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    session: Mapped["SportsSession"] = relationship("SportsSession", back_populates="registrations")
    user: Mapped["User"] = relationship("User", back_populates="sports_registrations")

    def __repr__(self) -> str:
        return f"<SportsReg id={self.id} session={self.session_id} user={self.user_id} status={self.status}>"


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(String(255), default="true")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self) -> str:
        return f"<SystemSetting {self.key}={self.value}>"


async def get_system_setting(session, key: str, default: str = "true") -> str:
    res = await session.execute(select(SystemSetting).where(SystemSetting.key == key))
    setting = res.scalars().first()
    if not setting:
        return default
    return setting.value


async def set_system_setting(session, key: str, value: str) -> None:
    res = await session.execute(select(SystemSetting).where(SystemSetting.key == key))
    setting = res.scalars().first()
    if setting:
        setting.value = value
    else:
        session.add(SystemSetting(key=key, value=value))


async def is_global_borrowing_enabled(session) -> bool:
    val = await get_system_setting(session, "is_library_borrowing_enabled", "true")
    return str(val).strip().lower() in ("true", "1", "yes")


async def set_global_borrowing_enabled(session, enabled: bool) -> None:
    await set_system_setting(session, "is_library_borrowing_enabled", "true" if enabled else "false")
