from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.types import JSON
from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key_hash = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class NdrEvent(Base):
    __tablename__ = "ndr_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    ndr_id = Column(String(64), nullable=False)
    awb = Column(String(64), nullable=False)
    brand = Column(String(128), nullable=True)
    reason_code = Column(String(64), nullable=False)
    courier_remark = Column(Text, nullable=True)
    attempt_no = Column(Integer, default=1, nullable=False)
    attempted_at = Column(String(64), nullable=True)
    payment_mode = Column(String(32), default="COD", nullable=False)
    cod_amount = Column(Integer, default=0, nullable=False)
    customer_name = Column(String(128), nullable=True)
    customer_phone_hash = Column(String(64), nullable=False)
    customer_phone_raw = Column(String(32), nullable=True)
    preferred_language = Column(String(16), nullable=True)
    orig_line1 = Column(Text, nullable=True)
    orig_city = Column(String(128), nullable=True)
    orig_pincode = Column(String(16), nullable=True)
    raw_payload = Column(JSON, nullable=False)
    status = Column(String(32), default="open", nullable=False)
    fetched_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("tenant_id", "ndr_id", name="uq_ndr_tenant_ndrid"),
        Index("ix_ndr_tenant_awb", "tenant_id", "awb"),
        Index("ix_ndr_tenant_status", "tenant_id", "status"),
    )


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String(64), primary_key=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    ndr_id = Column(String(64), nullable=False)
    awb = Column(String(64), nullable=False)
    channel = Column(String(16), default="live", nullable=False)
    state = Column(String(32), default="OPEN", nullable=False)
    language = Column(String(16), default="bilingual", nullable=False)
    unclear_count = Column(Integer, default=0, nullable=False)
    reminder_sent_at = Column(DateTime(timezone=True), nullable=True)
    human_takeover = Column(Boolean, default=False, nullable=False)
    taken_over_by = Column(String(64), nullable=True)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    closed_reason = Column(String(64), nullable=True)
    draft_slots = Column(JSON, default=dict, nullable=False)
    llm_cost_inr = Column(Numeric(10, 4), default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        Index("ix_conv_tenant_awb", "tenant_id", "awb"),
        Index("ix_conv_tenant_state", "tenant_id", "state"),
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(String(64), ForeignKey("conversations.id"), nullable=False, index=True)
    direction = Column(String(8), nullable=False)  # in | out
    sender = Column(String(16), nullable=False)    # customer | agent | human
    raw_text = Column(Text, nullable=False)
    masked_text = Column(Text, nullable=False)
    template_key = Column(String(64), nullable=True)
    intent = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class TmsWriteIntent(Base):
    __tablename__ = "tms_write_intents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    ndr_id = Column(String(64), nullable=False)
    awb = Column(String(64), nullable=False)
    conversation_id = Column(String(64), ForeignKey("conversations.id"), nullable=True)
    action = Column(String(32), nullable=False)  # reattempt | address | payment-mode | rto | opt-out
    payload = Column(JSON, nullable=False)
    idempotency_key = Column(String(128), unique=True, nullable=False)
    status = Column(String(24), default="pending", nullable=False)  # pending|inflight|confirmed|uncertain|failed
    attempts = Column(Integer, default=0, nullable=False)
    last_error = Column(Text, nullable=True)
    tms_response = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    confirmed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index(
            "uq_active_reattempt_per_ndr",
            "tenant_id",
            "ndr_id",
            unique=True,
            postgresql_where=text(
                "action = 'reattempt' AND status IN ('pending', 'inflight', 'confirmed', 'uncertain')"
            ),
            sqlite_where=text(
                "action = 'reattempt' AND status IN ('pending', 'inflight', 'confirmed', 'uncertain')"
            ),
        ),
    )


class OptOut(Base):
    __tablename__ = "opt_outs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    phone_hash = Column(String(64), nullable=False)
    source_ndr_id = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("tenant_id", "phone_hash", name="uq_optout_tenant_phone"),
    )


class PollState(Base):
    __tablename__ = "poll_state"

    tenant_id = Column(Integer, ForeignKey("tenants.id"), primary_key=True)
    last_page = Column(Integer, default=1, nullable=False)
    last_polled_at = Column(DateTime(timezone=True), nullable=True)
    cursor_meta = Column(JSON, default=dict, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=True)
    conversation_id = Column(String(64), nullable=True)
    actor = Column(String(64), nullable=False)
    action = Column(String(64), nullable=False)
    meta = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
