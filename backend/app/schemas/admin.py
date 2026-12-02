from typing import Literal

from pydantic import BaseModel, Field, ConfigDict


class TrainingDatasetRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    image_url: str = Field(min_length=1, max_length=1024)
    scam_category_id: int | None = Field(default=None, gt=0)
    is_anonymized: bool = False
    is_verified: bool = False


class TrainingDatasetReviewRequest(BaseModel):
    is_anonymized: bool | None = None
    is_verified: bool | None = None


class AiModelRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    version_name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=10000)
    is_active: bool = False


class AiModelUpdateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    description: str | None = Field(default=None, max_length=10000)
    is_active: bool | None = None


class AdminUserUpdateRequest(BaseModel):
    is_active: bool | None = None
    role: Literal["user", "admin"] | None = None


class FeedbackReviewUpdateRequest(BaseModel):
    review_status: Literal["pending", "verified", "dismissed"]


class SystemLogRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    action_type: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=10000)


class ModelEvaluationRequest(BaseModel):
    ai_model_id: int = Field(gt=0)
    macro_f1: float | None = Field(default=None, ge=0, le=1)
    recall: float | None = Field(default=None, ge=0, le=1)
    false_alarm_rate: float | None = Field(default=None, ge=0, le=1)
    explanation_usefulness: float | None = Field(default=None, ge=0, le=1)


class ScamKeywordRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    keyword: str = Field(min_length=2, max_length=255)
    category: str = Field(min_length=2, max_length=100)
    weight: int = Field(ge=1, le=50)
