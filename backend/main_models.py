from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Boolean, JSON
from sqlalchemy.orm import relationship
from database import Base
import datetime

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

    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    
    owner = relationship("GlobalUser", back_populates="organizations")
    memberships = relationship("Membership", back_populates="organization")

class GlobalUser(Base):
    __tablename__ = "global_users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String)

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
    
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    
    user = relationship("GlobalUser", back_populates="memberships")
    organization = relationship("Organization", back_populates="memberships")
