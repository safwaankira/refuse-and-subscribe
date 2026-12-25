"""Sentry spans for the agent loop, following the gen_ai conventions."""
import json, os
from contextlib import contextmanager
import sentry_sdk

NAME = "frontpage"


def init(release):
    # Blocked clicks arrive in bursts. With the default queue of 100 the SDK calls itself unhealthy and
    # quietly halves the trace sample rate, so whole runs go missing. An experiment wants every run.
    sentry_sdk.init(dsn=os.environ.get("SENTRY_DSN"), traces_sample_rate=1.0, release=release,
                    transport_queue_size=5000, enable_backpressure_handling=False,
                    environment=os.environ.get("FRONTPAGE_ENV", "experiment"))


def js(x):
    return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)


@contextmanager
def span(op, name, attrs):
    base = {"sentry.op": f"gen_ai.{op}", "gen_ai.operation.name": op, "gen_ai.agent.name": NAME}
    with sentry_sdk.start_span(name=name, attributes={**base, **attrs}) as s:
        yield s


def put(s, **kv):
    for k, v in kv.items():
        if v is not None:
            s.set_attribute(k.replace("__", "."), v)
