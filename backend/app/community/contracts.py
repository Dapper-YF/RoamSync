from datetime import time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

Kind = Literal["journal", "place", "route"]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ShareRequest(BaseModel):
    kind: Kind
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2400)]
    author: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
    city: Label
    cover: str | None = Field(default=None, max_length=120)
    day_id: UUID | None = None
    activity_ids: list[UUID] = Field(default_factory=list, max_length=20)
    share_costs: bool = False
    media_ids: list[UUID] = Field(default_factory=list, max_length=4)


class ConfirmShare(ShareRequest):
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    request_id: UUID | None = None


class EditPost(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2400)]
    expected_version: int = Field(gt=0)
    media_ids: list[UUID] | None = Field(default=None, max_length=4)


class ProfileUpdate(BaseModel):
    nickname: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
    avatar: int = Field(ge=0, le=2)


class ReportInput(BaseModel):
    category: Literal["privacy", "safety", "spam", "copyright", "other"]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800)]
    expected_revision: int | None = Field(default=None, gt=0)


class AppealInput(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800)]


class Decision(BaseModel):
    action: Literal["hide", "restore", "dismiss", "uphold", "reverse"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    expected_version: int = Field(gt=0)


class RestrictionInput(BaseModel):
    days: Literal[0, 1, 7, 30]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class ReleaseInput(BaseModel):
    read_only: bool


class ImportRequest(BaseModel):
    day_id: UUID
    stop_indices: list[int] = Field(min_length=1, max_length=20)
    start_time: time


class ConfirmImport(ImportRequest):
    expected_version: int = Field(gt=0)
    request_id: UUID
