"""Role 3 live demo: initial call -> paraphrase hit -> different-intent miss.

It sends real requests to a running backend and PRINTS what came back. It does
not fake or change any response; it only compares what it got with what we
expect to see and prints OK / DIFFERENT.

Usage (backend must be running with semantic mode):
  python scripts/demo_semantic.py --server-url http://127.0.0.1:8000
On AWS (from your laptop):  --server-url http://<EC2-public-IP>:8000
"""
import argparse
import json
from urllib.request import Request, urlopen

# Prompts were checked with the frozen model + threshold 0.96 (see docs/ROLE3_DEMO_GUIDE.md).
SCENARIOS = [
    ("1. Initial model call (empty cache)", "demo-001", "What is cloud computing?",
     dict(cache_hit=False, llm_called=True)),
    ("2. Paraphrase hit", "demo-002", "What's cloud computing?",
     dict(cache_hit=True, llm_called=False, matched_request_id="demo-001")),
    ("3. Different-intent miss", "demo-003", "What is edge computing?",
     dict(cache_hit=False, llm_called=True)),
]


def post(url, payload=None, timeout=130):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    url = args.server_url.rstrip("/")

    print("Reset:", post(f"{url}/cache/reset"))
    with urlopen(f"{url}/semantic/info", timeout=10) as response:
        print("Config:", json.load(response))

    for title, request_id, prompt, expected in SCENARIOS:
        print(f"\n=== {title} ===\nPrompt: {prompt}")
        reply = post(f"{url}/ask", {"request_id": request_id, "prompt": prompt, "mode": "semantic_cache"})
        answer = reply["answer"]
        reply["answer"] = answer[:90] + ("..." if len(answer) > 90 else "")
        for key in ("request_id", "cache_hit", "matched_request_id", "llm_called", "similarity",
                    "prompt_tokens", "completion_tokens", "answer"):
            print(f"  {key}: {reply.get(key)}")
        ok = all(reply.get(key) == value for key, value in expected.items())
        print("  expected:", expected, "->", "OK" if ok else "DIFFERENT (report this honestly)")


if __name__ == "__main__":
    main()
