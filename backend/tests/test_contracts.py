import asyncio
import socket

import pytest
from pydantic import ValidationError

from app.schemas import ResearchBrief, TaskCreate
from app.tools import ToolError, github_repo_from_url, validate_public_url


def test_task_input_limits():
    with pytest.raises(ValidationError):
        TaskCreate(question="太短")
    assert TaskCreate(question="比较两个可自托管 Agent 框架").question


def test_constraint_overlap_is_rejected():
    with pytest.raises(ValidationError):
        ResearchBrief(question="q", hard_constraints=["Python"], soft_preferences=["Python"])


def test_github_url_parser():
    assert github_repo_from_url("https://github.com/langchain-ai/langgraph") == ("langchain-ai", "langgraph")
    assert github_repo_from_url("https://example.com/repo") is None


@pytest.mark.asyncio
async def test_ssrf_blocks_private_address(monkeypatch):
    async def fake_getaddrinfo(*_args, **_kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(ToolError, match="内网"):
        await validate_public_url("http://example.com")

