"""Role 3 - check that the RUNNING backend uses the frozen configuration.

It asks GET /semantic/info and compares the answer with config/semantic_config.json:
embedding model, embedding revision that was really loaded, and the threshold.
Exit code 0 = everything matches, 1 = something is different (the final run must stop).

Usage:  python scripts/check_semantic_info.py --server-url http://127.0.0.1:8000
"""
import argparse
import json
import sys
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-url", default="http://127.0.0.1:8000")
    parser.add_argument("--config", default=str(ROOT / "config" / "semantic_config.json"))
    args = parser.parse_args()

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    with urlopen(args.server_url.rstrip("/") + "/semantic/info", timeout=10) as response:
        info = json.load(response)

    expected = {
        "embedding_model": config["embedding_model"],
        "embedding_revision": config["embedding_revision"],
        "threshold": config["semantic_threshold"],
    }
    problems = []
    for key, want in expected.items():
        got = info.get(key)
        status = "OK" if got == want else "DIFFERENT"
        print(f"{key}: server={got!r} config={want!r} -> {status}")
        if got != want:
            problems.append(key)
    if not info.get("answer_model"):
        problems.append("answer_model")
        print("answer_model: missing in /semantic/info")
    else:
        print(f"answer_model: {info['answer_model']} (must be the same model Role 2 used for the baselines)")

    if problems:
        print("FAILED: the backend does not use the frozen configuration: " + ", ".join(problems), file=sys.stderr)
        return 1
    print("Frozen configuration confirmed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
