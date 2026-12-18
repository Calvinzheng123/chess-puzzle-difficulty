"""Serve the built app and API on one loopback port."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from app.api import create_app


def create_demo():
    site = FastAPI(docs_url=None, redoc_url=None)
    site.mount("/api", create_app())
    site.mount("/", StaticFiles(directory="frontend/dist", html=True))
    return site
