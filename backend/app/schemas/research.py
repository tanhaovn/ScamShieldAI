from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class PredictionCase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    id: str = Field(min_length=1, max_length=120)
    kind: Literal["text", "url", "image", "document", "media"]
    expected: Literal["an_toan", "nghi_ngo", "nguy_hiem"]
    predicted: Literal["an_toan", "nghi_ngo", "nguy_hiem"]
    source: str = Field(min_length=1, max_length=200)
    sample_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class ResearchEvaluationInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    dataset_name: str = Field(min_length=1, max_length=150)
    source: str = Field(min_length=1, max_length=500)
    provenance: Literal["synthetic_fixture", "external_unverified", "declared_holdout"]
    label_scheme: Literal["binary", "three_class"]
    detector_version: str = Field(default="unspecified", min_length=1, max_length=200)
    cases: list[PredictionCase] = Field(min_length=1, max_length=10000)

    @model_validator(mode="after")
    def unique_samples(self):
        if len({row.id for row in self.cases}) != len(self.cases):
            raise ValueError("Duplicate sample IDs")
        if len({row.sample_sha256 for row in self.cases}) != len(self.cases):
            raise ValueError("Duplicate sample contents; deduplicate the test set first")
        return self
