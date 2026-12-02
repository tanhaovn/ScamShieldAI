"""
Model ORM ánh xạ tới các bảng trong schema.sql.
"""
from sqlalchemy import Boolean, Column, DECIMAL, Float, Integer, String, Text, JSON, ForeignKey, TIMESTAMP, Enum, UniqueConstraint, func
from sqlalchemy.orm import relationship
from backend.app.db.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(255))
    role = Column(Enum("user", "admin", name="user_role"), default="user")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(TIMESTAMP, server_default=func.now())
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())

    scans = relationship("ScanHistory", back_populates="user")
    training_dataset = relationship("TrainingDataset", back_populates="uploader")
    logs = relationship("SystemActivityLog", back_populates="admin")
    auth_identities = relationship("AuthIdentity", back_populates="user", cascade="all, delete-orphan")
    profile = relationship("UserProfile", uselist=False, cascade="all, delete-orphan")


class UserProfile(Base):
    """Optional profile media and account type, supported on existing user databases."""

    __tablename__ = "user_profiles"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    avatar_url = Column(Text, nullable=True)
    account_type = Column(String(20), nullable=False, default="personal")


class AuthIdentity(Base):
    """Liên kết tài khoản nội bộ với nhà cung cấp đăng nhập bên ngoài."""

    __tablename__ = "auth_identities"
    __table_args__ = (
        UniqueConstraint("provider", "provider_subject", name="uq_auth_identity_provider_subject"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    provider = Column(String(50), nullable=False)
    provider_subject = Column(String(255), nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now())

    user = relationship("User", back_populates="auth_identities")


class ScamCategory(Base):
    __tablename__ = "scam_categories"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(50), unique=True, nullable=False)
    display_name = Column(String(150), nullable=False)
    description = Column(Text)

    scans = relationship("ScanHistory", back_populates="category")
    datasets = relationship("TrainingDataset", back_populates="category")


class ScanHistory(Base):
    __tablename__ = "scan_history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    image_url = Column(String(1024), nullable=False)
    original_filename = Column(String(512))
    extracted_text = Column(Text)
    scam_category_id = Column(Integer, ForeignKey("scam_categories.id", ondelete="SET NULL"))
    risk_score = Column(Integer, nullable=False)
    risk_level = Column(Enum("an_toan", "nghi_ngo", "nguy_hiem", name="risk_level"), nullable=False)
    explanation = Column(Text)
    highlighted_regions = Column(JSON)
    suggested_action = Column(Text)
    created_at = Column(TIMESTAMP, server_default=func.now())

    user = relationship("User", back_populates="scans")
    category = relationship("ScamCategory", back_populates="scans")


class TrainingDataset(Base):
    __tablename__ = "training_dataset"

    id = Column(Integer, primary_key=True, index=True)
    image_url = Column(String(1024), nullable=False)
    scam_category_id = Column(Integer, ForeignKey("scam_categories.id", ondelete="SET NULL"))
    is_anonymized = Column(Boolean, nullable=False, default=False)
    is_verified = Column(Boolean, nullable=False, default=False)
    uploaded_by = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now())

    category = relationship("ScamCategory", back_populates="datasets")
    uploader = relationship("User", back_populates="training_dataset")


class AiModel(Base):
    __tablename__ = "ai_models"

    id = Column(Integer, primary_key=True, index=True)
    version_name = Column(String(100), unique=True, nullable=False)
    description = Column(Text)
    is_active = Column(Boolean, nullable=False, default=False)
    created_at = Column(TIMESTAMP, server_default=func.now())

    evaluations = relationship("ModelEvaluation", back_populates="model")


class ModelEvaluation(Base):
    __tablename__ = "model_evaluations"

    id = Column(Integer, primary_key=True, index=True)
    ai_model_id = Column(Integer, ForeignKey("ai_models.id", ondelete="CASCADE"), nullable=False)
    macro_f1 = Column(DECIMAL(5, 4))
    recall = Column(DECIMAL(5, 4))
    false_alarm_rate = Column(DECIMAL(5, 4))
    explanation_usefulness = Column(DECIMAL(5, 4))
    evaluated_at = Column(TIMESTAMP, server_default=func.now())

    model = relationship("AiModel", back_populates="evaluations")


class SystemActivityLog(Base):
    __tablename__ = "system_activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    admin_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    action_type = Column(String(100), nullable=False)
    description = Column(Text)
    created_at = Column(TIMESTAMP, server_default=func.now())

    admin = relationship("User", back_populates="logs")


class ScanFeedback(Base):
    """User validation used to audit false positives and missed scams."""

    __tablename__ = "scan_feedback"

    id = Column(Integer, primary_key=True, index=True)
    scan_id = Column(Integer, ForeignKey("scan_history.id", ondelete="SET NULL"), nullable=True, index=True)
    client_scan_id = Column(String(100), nullable=True, index=True)
    verdict = Column(Enum("correct", "false_alarm", "missed_scam", name="feedback_verdict"), nullable=False)
    predicted_level = Column(String(30), nullable=False)
    risk_score = Column(Integer, nullable=False)
    source_type = Column(String(30), nullable=False)
    original_filename = Column(String(512))
    note = Column(Text)
    evidence_snapshot = Column(JSON)
    review_status = Column(String(30), nullable=False, default="pending")
    created_at = Column(TIMESTAMP, server_default=func.now())


class ScamKeyword(Base):
    __tablename__ = "scam_keywords"

    id = Column(Integer, primary_key=True, index=True)
    keyword = Column(String(255), nullable=False, unique=True)
    category = Column(String(100), nullable=False)
    weight = Column(Integer, nullable=False, default=10)
    created_at = Column(TIMESTAMP, server_default=func.now())


class VisitorDevice(Base):
    """A privacy-conscious installation record used for the admin device map."""

    __tablename__ = "visitor_devices"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String(100), nullable=False, unique=True, index=True)
    device_name = Column(String(160))
    platform = Column(String(120))
    browser = Column(String(120))
    user_agent = Column(String(1000))
    ip_address = Column(String(64))
    latitude = Column(Float)
    longitude = Column(Float)
    location_accuracy = Column(Float)
    location_permission = Column(String(30), nullable=False, default="unknown")
    visit_count = Column(Integer, nullable=False, default=1)
    first_seen_at = Column(TIMESTAMP, server_default=func.now())
    last_seen_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())


class Organization(Base):
    __tablename__ = 'organizations'
    id = Column(Integer, primary_key=True)
    name = Column(String(160), nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now())


class OrganizationMember(Base):
    __tablename__ = 'organization_members'
    organization_id = Column(Integer, ForeignKey('organizations.id', ondelete='CASCADE'), primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    role = Column(String(20), nullable=False, default='member')


class Incident(Base):
    __tablename__ = 'incidents'
    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False, index=True)
    created_by = Column(Integer, ForeignKey('users.id'), nullable=False)
    scan_id = Column(Integer, ForeignKey('scan_history.id', ondelete='SET NULL'))
    title = Column(String(200), nullable=False)
    status = Column(String(20), nullable=False, default='open')
    priority = Column(String(20), nullable=False, default='medium')
    assignee_id = Column(Integer, ForeignKey('users.id'))
    risk_score = Column(Integer, nullable=False)
    evidence = Column(JSON, nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now())
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())


class IncidentEvent(Base):
    __tablename__ = 'incident_events'
    id = Column(Integer, primary_key=True)
    incident_id = Column(Integer, ForeignKey('incidents.id', ondelete='CASCADE'), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    action = Column(String(40), nullable=False)
    note = Column(Text)
    created_at = Column(TIMESTAMP, server_default=func.now())


class ExplanationRating(Base):
    __tablename__ = 'explanation_ratings'
    __table_args__ = (UniqueConstraint('scan_id', 'user_id', name='uq_explanation_rating'),)
    id = Column(Integer, primary_key=True)
    scan_id = Column(Integer, ForeignKey('scan_history.id', ondelete='CASCADE'), nullable=False)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    usefulness = Column(Integer, nullable=False)
    note = Column(Text)
    created_at = Column(TIMESTAMP, server_default=func.now())


class ResearchEvaluation(Base):
    __tablename__ = 'research_evaluations'
    id = Column(Integer, primary_key=True)
    admin_id = Column(Integer, ForeignKey('users.id', ondelete='SET NULL'))
    report = Column(JSON, nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now())
