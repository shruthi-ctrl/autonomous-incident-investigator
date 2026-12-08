"""Pydantic request/response models for the REST API."""
from __future__ import annotations
from pydantic import BaseModel, Field, HttpUrl


class GithubRepoIn(BaseModel):
    url: str = Field(..., max_length=300, examples=["https://github.com/owner/repo"])


class InvestigationIn(BaseModel):
    repo_id: str = Field(..., min_length=4, max_length=40)
    description: str = Field("", max_length=5000)
    log_text: str = Field("", max_length=200_000)


class QuestionIn(BaseModel):
    repo_id: str
    question: str = Field(..., min_length=3, max_length=1000)
    session_id: str | None = Field(None, max_length=40)


class RepoOut(BaseModel):
    id: str
    name: str
    source: str
    status: str
    file_count: int = 0
    chunk_count: int = 0
