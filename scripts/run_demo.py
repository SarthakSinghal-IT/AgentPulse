"""Launch a demo workflow and print its persisted events."""
import argparse
import json
import time
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=["success", "failure", "expensive"])
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    body = json.dumps({"scenario": args.scenario}).encode()
    with urlopen(Request(args.url + "/api/demo/launch", body, {"Content-Type": "application/json"})) as res:
        trace_id = json.load(res)["trace_id"]
    seen = set()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        with urlopen(args.url + "/api/traces/" + trace_id) as res:
            trace = json.load(res)
        for event in trace["events"]:
            if event["event_id"] not in seen:
                seen.add(event["event_id"])
                print(event["timestamp"], event["agent_id"], event["event_type"], event["status"])
        if trace["workflow"]["status"] != "running":
            break
        time.sleep(.25)
    else:
        raise SystemExit("Demo did not complete within 30 seconds")


if __name__ == "__main__":
    main()
