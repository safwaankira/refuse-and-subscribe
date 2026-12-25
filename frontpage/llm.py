"""One small OpenAI-compatible client with a hard spending cap in code."""
import json, os, re, threading, time, urllib.error, urllib.request

BASE = os.environ.get("FRONTPAGE_BASE_URL", "https://cloud-api.near.ai/v1")
MODEL = os.environ.get("FRONTPAGE_MODEL", "Qwen/Qwen3.8-27B")
PRICE = {"Qwen/Qwen3.8-27B": (0.04, 1.35), "deepseek-ai/DeepSeek-V4.1-Flash-1214": (0.3, 1.2)}  # USD per 1M tokens, input and output
CAP_USD = float(os.environ.get("FRONTPAGE_CAP_USD", "0.50"))
_spent, _lock = 0.0, threading.Lock()


class CapReached(RuntimeError):
    pass


def _key():
    if os.environ.get("FRONTPAGE_API_KEY"):
        return os.environ["FRONTPAGE_API_KEY"]
    text = open(os.path.expanduser(os.environ["FRONTPAGE_KEY_FILE"])).read()
    return re.search(r"sk-[A-Za-z0-9_\\-]+", text).group(0)


def cost(model, inp, out):
    a, b = PRICE.get(model, (1.0, 5.0))
    return (inp * a + out * b) / 1e6


def spent():
    return _spent


def chat(messages, tools):
    global _spent
    if _spent >= CAP_USD:
        raise CapReached(f"spending cap of ${CAP_USD} reached")
    body = {"model": MODEL, "messages": messages, "tools": tools, "temperature": 0.2, "max_tokens": 700,
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(BASE + "/chat/completions", json.dumps(body).encode(),
                                 {"Authorization": "Bearer " + _key(), "Content-Type": "application/json",
                                  "User-Agent": "frontpage/0.1"})
    for i in range(5):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                d = json.load(r)
            break
        except urllib.error.HTTPError as e:
            if e.code not in (408, 429, 500, 502, 503, 504) or i == 4:
                raise RuntimeError(f"model HTTP {e.code}: {e.read()[:300]!r}") from None
            time.sleep(2 * (i + 1))
        except (TimeoutError, urllib.error.URLError):
            if i == 4:
                raise
            time.sleep(2 * (i + 1))
    u = d.get("usage") or {}
    with _lock:
        _spent += cost(MODEL, u.get("prompt_tokens", 0), u.get("completion_tokens", 0))
    return d
