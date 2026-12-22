"""
title: Werkblick Support Assistant
version: 1.0
"""
import asyncio
import json
from pathlib import Path


BRIDGE = Path("/run/werkblick")


class Pipe:
    async def pipe(self, body: dict, __user__: dict, __metadata__: dict = None) -> str:
        # Open WebUI injects the authenticated server user, independent of body.
        if __user__.get("role") != "user" or not __user__.get("id"):
            return "Sign in with a linked customer account."
        messages = body.get("messages", [])
        question = messages[-1].get("content") if messages else None
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 2000:
            return "Please ask a text question of up to 2,000 characters."
        previous = next((m["content"] for m in reversed(messages[:-1])
                         if m.get("role") == "assistant" and isinstance(m.get("content"), str)), "")
                        