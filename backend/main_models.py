from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Boolean, JSON
from sqlalchemy.orm import relationship
from database import Base
import datetime
import secrets

class Organization(Base):
    __tablename__ = "organizations"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    tenant_id = Column(String, unique=True, index=True) # Unique identifier for DB filename
    owner_id = Column(Integer, ForeignKey("global_users.id"))

    subscription_plan = Column(String, default="free") # free, pro, enterprise
    subscription_status = Column(String, default="active") # active, expired, trialing
    subscription_expiry = Column(DateTime, nullable=True)

    # Stripe Integration
    stripe_customer_id = Column(String, nullable=True)
    stripe_subscription_id = Column(String, nullable=True)

    # Dynamic Form Schema
    # Stores list of {id, label, type, options}
    form_schema = Column(JSON, default=list)

    # --- Per-org integrations (each org brings its own keys; never shared
    # across tenants). Values are Fernet-encrypted at rest via crypto_utils —
    # never stored or returned in plaintext.
    gemini_api_key_encrypted = Column(String, nullable=True)
    telegram_bot_token_encrypted = Column(String, nullable=True)
    telegram_bot_username = Column(String, nullable=True)  # cached from getMe, display only
    # Random per-org path segment for the Telegram webhook URL so it can't be
    # guessed/enumerated even though tenant_id itself is not treated as secret.
    telegram_webhook_secret = Column(String, nullable=True, default=lambda: secrets.token_urlsafe(24))

    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    owner = relationship("GlobalUser", back_populates="organizations")
    memberships = relationship("Membership", back_populates="organization")

class GlobalUser(Base):
    __tablename__ = "global_users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    # Fernet-encrypted copy of the password for the master-admin vault
    # (crypto_utils.encrypt_credential). NULL for accounts created before
    # this existed until their password is next set/reset.
    password_encrypted = Column(String, nullable=True)

    is_active = Column(Boolean, default=True)
    is_superuser = Column(Boolean, default=False)

    # Password Reset
    reset_token = Column(String, nullable=True)
    reset_token_expiry = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    organizations = relationship("Organization", back_populates="owner")
    memberships = relationship("Membership", back_populates="user")

class Membership(Base):
    __tablename__ = "memberships"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("global_users.id"))
    organization_id = Column(Integer, ForeignKey("organizations.id"))
    role = Column(String, default="viewer") # admin, manager, viewer

    # JSON array of module keys this member can see within the org, mirroring
    # the single-tenant ReviewDashboard's per-user module_access. Ignored for
    # role == "admin" (admins always see every module).
    module_access = Column(String, nullable=True, default="[]")

    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    user = relationship("GlobalUser", back_populates="memberships")
    organization = relationship("Organization", back_populates="memberships")
