"""API routers mounted by the application."""

from __future__ import annotations

from fastapi import APIRouter

from app.routers import (
    air_quality,
    auth,
    chat,
    indoor,
    notifications,
    planner,
    profiles,
    settings,
    system,
)

routers: tuple[APIRouter, ...] = (
    system.router,
    auth.router,
    profiles.router,
    air_quality.router,
    chat.router,
    notifications.router,
    planner.router,
    indoor.router,
    settings.router,
)

__all__ = ["routers"]
