"""Pydantic request/response schemas."""
from datetime import date
from pydantic import BaseModel, Field, field_validator


class EtfCreate(BaseModel):
    ticker: str = Field(min_length=1, max_length=20)

    @field_validator("ticker")
    @classmethod
    def normalize(cls, v: str) -> str:
        return v.strip().upper()


class LotIn(BaseModel):
    shares: float = Field(gt=0)
    purchase_price: float = Field(gt=0, description="EUR per share")
    purchase_date: date
    note: str = Field(default="", max_length=200)
    owner_id: int | None = None


class OwnerIn(BaseModel):
    name: str = Field(max_length=40)

    @field_validator("name")
    @classmethod
    def normalize(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("name must not be empty")
        return v


class LoginIn(BaseModel):
    password: str


class RefreshIn(BaseModel):
    what: str = Field(default="all", pattern="^(quotes|history|holdings|snapshot|all)$")
