from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

SuggestionStatus = Literal["pending", "approved", "rejected"]


class SuggestionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    ingredients_text: str = Field(min_length=3, max_length=3000)
    steps_text: str = Field(min_length=3, max_length=5000)
    image_url: str | None = Field(default=None, max_length=500)
    contributor_name: str | None = Field(default=None, max_length=80)  # empty = anonymous

    @field_validator("description", "image_url", "contributor_name")
    @classmethod
    def _empty_to_none(cls, value: str | None) -> str | None:
        return value or None


class SuggestionResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    ingredients_text: str
    steps_text: str
    image_url: str | None
    contributor_name: str | None
    status: SuggestionStatus
    admin_note: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AdminSuggestionResponse(SuggestionResponse):
    profile_id: UUID
    reviewed_at: datetime | None
    meal_id: UUID | None


class AdminSuggestionUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    status: SuggestionStatus
    admin_note: str | None = Field(default=None, max_length=500)
    meal_id: UUID | None = None