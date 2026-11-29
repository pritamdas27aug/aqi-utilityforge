"""Request models shared by the API routers."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RegisterInput(BaseModel):
    username: str = Field(min_length=3, max_length=48)
    display_name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=12, max_length=256)
    confirm_password: str = Field(min_length=12, max_length=256)
    age: int = Field(ge=1, le=120)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    medical_notes: str = Field(default="", max_length=1500)
    recovery_question: str = Field(min_length=5, max_length=200)
    recovery_answer: str = Field(min_length=2, max_length=200)


class LoginInput(BaseModel):
    username: str = Field(min_length=1, max_length=48)
    password: str = Field(min_length=1, max_length=256)
    remember_me: bool = True


class RecoveryQuestionInput(BaseModel):
    username: str = Field(min_length=2, max_length=48)


class ResetPasswordInput(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    answer: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=12, max_length=256)
    confirm_password: str = Field(min_length=12, max_length=256)


class RecoveryAnswerInput(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    question: str = Field(min_length=5, max_length=200)
    answer: str = Field(min_length=2, max_length=200)


class ProfileInput(BaseModel):
    member_name: str = Field(min_length=1, max_length=80)
    relationship: str = Field(default="Family member", max_length=40)
    age: int = Field(ge=1, le=120)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    medical_notes: str = Field(default="", max_length=1500)
    gender: Literal["Prefer not to say", "Female", "Male", "Non-binary", "Prefer to self-describe"] = (
        "Prefer not to say"
    )


class AirQualityInput(BaseModel):
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(default="", max_length=150)


class CoordinatesInput(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0, le=100000)


class ChatInput(BaseModel):
    question: str = Field(min_length=2, max_length=4000)
    profile_id: int
    city: str = Field(default="", max_length=100)
    state: str = Field(default="", max_length=150)
    share_health_details: bool = False
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0, le=100000)


class NotificationInput(BaseModel):
    profile_id: int | None = None
    city: str = Field(default="", max_length=100)
    state: str = Field(default="", max_length=150)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0, le=100000)


class IndoorReadingInput(BaseModel):
    location_name: str = Field(min_length=1, max_length=80)
    location_type: str = Field(default="room", max_length=20)
    pm25: float | None = Field(default=None, ge=0, le=5000)
    pm10: float | None = Field(default=None, ge=0, le=5000)
    device_aqi: float | None = Field(default=None, ge=0, le=1000)
    source_label: str = Field(default="Manual reading", max_length=100)
    notes: str = Field(default="", max_length=500)


class DailyPlanInput(BaseModel):
    profile_id: int
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    trip_count: int = Field(default=2, ge=0, le=30)
    travel_mode: str = Field(default="Not decided", max_length=50)


__all__ = [
    "AirQualityInput",
    "ChatInput",
    "CoordinatesInput",
    "DailyPlanInput",
    "IndoorReadingInput",
    "LoginInput",
    "NotificationInput",
    "ProfileInput",
    "RecoveryAnswerInput",
    "RecoveryQuestionInput",
    "RegisterInput",
    "ResetPasswordInput",
]
