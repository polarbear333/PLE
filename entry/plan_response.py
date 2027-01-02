"""Local PLE profile. Only the host application can sign in or hold plan credentials."""
from types import SimpleNamespace


class InvalidTurn(RuntimeError):
    """No executable response. Do not automatically replay a rejected call."""


def payload(model, items, tools, choice="auto"):
    # A local PLE development connection accepts stateless Responses only.
    data = []
    for item in items:
        if item.get("role") == "system":
            item = {**item, "role": "developer"}
        data.append(item)
    params = dict(model=model, stream=True, store=False, input=data,
                  include=["reasoning.encrypted_content"])
    if tools and choice != "none":
        group = [dict(t["function"], type="function", strict=False) for t in tools]
        params["tools"] = [dict(type="namespace", name="ple",
                                description="Tools in the current engineering task.", tools=group)]
        params["tool_choice"] = choice
    return params


def accounting(usage):
    if not isinstance(usage, dict):
        raise InvalidTurn("No final usage")
    i, o = usage.get("input_tokens"), usage.get("output_tokens")
    cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
    hidden = (usage.get("output_tokens_details") or {}).get("reasoning_tokens", 0)
    if (not all(type(n) is int and n >= 0 for n in (i,o,cached,hidden))
            or i == 0 or cached > i or hidden > o
            or usage.get("total_tokens",i+o) != i+o):
        raise InvalidTurn("Inconsistent final usage")
    return SimpleNamespace(prompt_tokens=i, completion_tokens=o,
                           prompt_tokens_details=SimpleNamespace(cached_tokens=cached))


async def request(client, model, items, tools, choice="auto"):
    # Do not expose text, partial arguments, or pending tools before completion.
    stream = await client.responses.create(**payload(model, items, tools, choice))
    try:
        async for event in stream:
            if event.type in ("error", "response.failed", "response.incomplete"):
                raise InvalidTurn("Interrupted subscription response")
            if event.type != "response.completed":
                continue
            done = event.response.model_dump(exclude_none=True)
            if done.get("status") != "completed" or done.get("error"):
                raise InvalidTurn("Invalid terminal state")
            counts = accounting(done.get("usage"))
            outputs = done.get("output")
            allowed = {t["function"]["name"] for t in tools}
            ids = set()
            if not isinstance(outputs, list):
                raise InvalidTurn("Missing response items")
            for item in outputs:
                if item.get("type") == "function_call":
                    if (item.get("namespace") not in (None, "ple")
                            or item.get("name") not in allowed or choice == "none"
                            or not item.get("call_id") or item["call_id"] in ids
                            or not isinstance(item.get("arguments"),str)
                            or item.get("status","completed") != "completed"):
                        raise InvalidTurn("Invalid tool call")
                    ids.add(item["call_id"])
                elif item.get("type") not in ("message","reasoning","compaction"):
                    raise InvalidTurn("Unexpected output type")
            return dict(output=outputs, accounting=counts)
        raise InvalidTurn("No completed response")
    finally:
        await stream.close()
