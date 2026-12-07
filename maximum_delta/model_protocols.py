"""Normalize supported provider protocols; no credentials enter stored metadata."""

from urllib.parse import quote


def request_spec(provider, key, system, context):
    root = provider["base_url"].rstrip("/")
    protocol = provider.get("protocol", "compatible")
    model = provider["model"]
    if protocol == "anthropic":
        return (
            root + "/messages",
            {"x-api-key": key, "anthropic-version": "2023-06-01"},
            {
                "model": model,
                "max_tokens": 2000,
                "system": system,
                "messages": [{"role": "user", "content": context}],
            },
        )
    if protocol == "gemini":
        return (
            root + "/models/" + quote(model, safe="") + ":generateContent",
            {"x-goog-api-key": key},
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": context}]}],
                "generationConfig": {
                    "maxOutputTokens": 2000,
                    "responseMimeType": "application/json",
                },
            },
        )
    return (
        root + "/chat/completions",
        {"Authorization": f"Bearer {key}"},
        {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": context},
            ],
            "max_tokens": 2000,
            "response_format": {"type": "json_object"},
        },
    )


def response_content(provider, body):
    if not isinstance(body, dict):
        raise ValueError("Provider response must be an object")
    protocol = provider.get("protocol", "compatible")
    if protocol == "anthropic":
        if body.get("stop_reason") == "max_tokens":
            raise ValueError("Truncated research response")
        content = "".join(
            block["text"] for block in body["content"] if block.get("type") == "text"
        )
        usage = body.get("usage")
        if usage is not None and not isinstance(usage, dict):
            raise ValueError("Invalid usage metadata")
        usage = {
            "prompt_tokens": (usage or {}).get("input_tokens"),
            "completion_tokens": (usage or {}).get("output_tokens"),
        }
    elif protocol == "gemini":
        candidate = body["candidates"][0]
        if candidate.get("finishReason") not in (None, "STOP"):
            raise ValueError("Incomplete research response")
        content = "".join(
            p.get("text", "")
            for p in candidate["content"]["parts"]
            if not p.get("thought")
        )
        usage = body.get("usageMetadata")
        if usage is not None and not isinstance(usage, dict):
            raise ValueError("Invalid usage metadata")
        usage = {
            "prompt_tokens": (usage or {}).get("promptTokenCount"),
            "completion_tokens": (usage or {}).get("candidatesTokenCount"),
        }
    else:
        choice = body["choices"][0]
        if choice.get("finish_reason") not in (None, "stop"):
            raise ValueError("Incomplete research response")
        content = choice["message"]["content"]
        usage = body.get("usage")
    if not isinstance(content, str):
        raise ValueError("Provider content must be text")
    return content, {} if usage is None else usage
