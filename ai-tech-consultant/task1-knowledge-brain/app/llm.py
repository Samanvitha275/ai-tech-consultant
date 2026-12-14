import json, os, re, time
import anthropic

FAST = os.getenv("MODEL_FAST", "claude-haiku-5-5")
STRONG = os.getenv("MODEL_STRONG", "claude-sonnet-5-5")
PRICES: dict = json.loads(os.getenv("PRICES_USD_PER_MTOK") or "{}")
_client = None


def client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(max_retries=3, timeout=60)
    return _client


def cost(model: str, i: int, o: int):
    p = PRICES.get(model)
    return None if not p else (i * p[0] + o * p[1]) / 1e6


async def ask(model: str, system: str, content, max_tokens: int = 900):
    t = time.perf_counter()
    r = await client().messages.create(model=model, max_tokens=max_tokens, system=system,
                                       messages=[{"role": "user", "content": content}])
    text = "".join(b.text for b in r.content if b.type == "text")
    u = {"model": model, "in": r.usage.input_tokens, "out": r.usage.output_tokens,
         "ms": int((time.perf_counter() - t) * 1000), "cost_usd": cost(model, r.usage.input_tokens, r.usage.output_tokens)}
    return text, u


def parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in model output")
    return json.loads(m.group(0))


def merge_usage(a: dict, b: dict) -> dict:
    ca, cb = a.get("cost_usd"), b.get("cost_usd")
    return {"model": a.get("model") or b.get("model"), "in": a.get("in", 0) + b.get("in", 0), "out": a.get("out", 0) + b.get("out", 0),
            "ms": a.get("ms", 0) + b.get("ms", 0), "cost_usd": None if ca is None and cb is None else (ca or 0) + (cb or 0)}
