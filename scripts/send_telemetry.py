"""Run with python -m scripts.send_telemetry."""
import argparse
import time
from uuid import uuid4

from sdk.client import Client


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    client = Client(parser.parse_args().url)
    trace_id, span_id = uuid4().hex, uuid4().hex
    context = dict(trace_id=trace_id, workflow_id=trace_id, span_id=span_id, agent_id="catalog-example")
    start = client.event(**context, event_type="start", status="running",
                         metadata={"agent_name": "Catalog Example", "label": "Catalog summary", "input": "Create a product summary"})
    client.send(start)
    clock = time.monotonic()
    output = "Catalog summary: 3 products available"
    time.sleep(.15)
    client.send(client.event(**context, event_type="finish", status="success",
                             duration_ms=round((time.monotonic() - clock) * 1000),
                             input_tokens=12, output_tokens=11, estimated_cost=.00018,
                             metadata={"output": output}))
    client.send(client.event(**context, event_type="workflow", status="success", metadata={"output": output}))
    assert not client.send(start), "Duplicate event should be ignored"
    print(f"Ingested external trace {trace_id}; duplicate event ignored")


if __name__ == "__main__":
    main()
