#!/usr/bin/env python3
"""Role 1 - preprocess QQP and build dev / validation / test workloads.

Usage:
  python scripts/build_workloads.py --version v1 --seed 42 --out data/v1
  python scripts/build_workloads.py --version v1 --qqp-path quora_duplicate_questions.tsv --out data/v1

Outputs (in --out):
  requests_{dev,val,test}.csv   request_id,prompt,pair_id      (ordered; replay top to bottom)
  eval_{dev,val,test}.jsonl     one JSON per request: request_id, acceptable_prior_ids, pair_id, type, role
  manifest.json                 source, seed, counts before/after each cleaning step, checksums
"""
import argparse, csv, hashlib, json, random, re, sys, unicodedata, datetime, platform
from collections import Counter
from pathlib import Path
import pandas as pd


def clean_ws(s):
    return re.sub(r"\s+", " ", str(s)).strip()


def norm(s):
    """Normalized form used ONLY for duplicate / split-leak checks."""
    s = unicodedata.normalize("NFKC", str(s)).lower()
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"[\s?.!,;:]+$", "", s)


def jaccard(a, b):
    A, B = set(a.split()), set(b.split())
    return len(A & B) / len(A | B) if (A | B) else 0.0


def load_qqp(path):
    if path:
        p = Path(path)
        if p.suffix in (".tsv", ".txt"):
            df = pd.read_csv(p, sep="\t", dtype=str, quoting=3, on_bad_lines="skip", keep_default_na=False)
        else:
            df = pd.read_csv(p, dtype=str, on_bad_lines="skip", keep_default_na=False)
        if "is_duplicate" in df.columns and "label" not in df.columns:
            df = df.rename(columns={"is_duplicate": "label"})
        source = f"local file {p.name}"
    else:
        from datasets import load_dataset  # pip install datasets
        ds = load_dataset("nyu-mll/glue", "qqp")
        df = pd.concat([ds["train"].to_pandas(), ds["validation"].to_pandas()], ignore_index=True)
        source = "HuggingFace nyu-mll/glue, config qqp, splits train+validation (test split has no labels)"
    missing = {"question1", "question2", "label"} - set(df.columns)
    if missing:
        sys.exit(f"QQP file is missing columns: {missing}")
    return df[["question1", "question2", "label"]].copy(), source


def preprocess(df, min_words, max_words):
    steps = [("raw rows", len(df))]
    for c in ("question1", "question2"):
        df[c] = df[c].fillna("").map(clean_ws)
    df = df[(df.question1 != "") & (df.question2 != "")]
    steps.append(("after removing empty questions", len(df)))

    df = df.copy()
    df["label"] = pd.to_numeric(df["label"], errors="coerce")
    df = df[df.label.isin([0, 1])].copy()
    df["label"] = df.label.astype(int)
    steps.append(("after removing unusable labels (not 0/1, e.g. -1 or missing)", len(df)))

    nw1, nw2 = df.question1.str.split().str.len(), df.question2.str.split().str.len()
    df = df[(nw1 >= min_words) & (nw2 >= min_words) & (nw1 <= max_words) & (nw2 <= max_words)].copy()
    steps.append((f"after keeping questions of {min_words}-{max_words} words", len(df)))

    df["n1"], df["n2"] = df.question1.map(norm), df.question2.map(norm)
    df = df[df.n1 != df.n2].copy()
    steps.append(("after removing pairs whose two questions are identical after normalization", len(df)))

    df["key"] = [min(a, b) + "\x1f" + max(a, b) for a, b in zip(df.n1, df.n2)]
    conflict = df.groupby("key").label.nunique()
    conflict = set(conflict[conflict > 1].index)
    df = df[~df.key.isin(conflict)]
    steps.append((f"after removing {len(conflict)} pairs with conflicting labels", len(df)))
    df = df.drop_duplicates("key").copy()
    steps.append(("after removing duplicate pairs (order-insensitive)", len(df)))

    cnt = Counter(df.n1.tolist() + df.n2.tolist())
    df = df[[cnt[a] == 1 and cnt[b] == 1 for a, b in zip(df.n1, df.n2)]].copy()
    steps.append(("after keeping only pairs whose questions appear in no other pair (no hidden duplicates)", len(df)))
    return df.reset_index(drop=True), steps


def draw(pool, k, name):
    if len(pool) < k:
        sys.exit(f"Not enough '{name}' pairs: need {k}, have {len(pool)}. Lower --val-pairs/--test-pairs.")
    out, pool[:] = pool[:k], pool[k:]
    return out


def build_split(prefix, n_pairs, pools, rng):
    per = n_pairs // 4
    counts = {"exact": per, "paraphrase": per, "different_hard": per, "different_easy": n_pairs - 3 * per}
    src = {"exact": "dup", "paraphrase": "dup", "different_hard": "hard", "different_easy": "easy"}
    pairs = []
    for typ, k in counts.items():
        pairs += [(typ, r) for r in draw(pools[src[typ]], k, typ)]
    rng.shuffle(pairs)
    reqs, evals = [], []
    for i, (typ, r) in enumerate(pairs, 1):
        pid, a_id, b_id = f"{prefix}-p{i:04d}", f"{prefix}-{2*i-1:04d}", f"{prefix}-{2*i:04d}"
        if typ == "exact":
            a = b = r["question1"]
        else:
            a, b = (r["question2"], r["question1"]) if rng.random() < 0.5 else (r["question1"], r["question2"])
        reuse = typ in ("exact", "paraphrase")
        reqs += [(a_id, a, pid), (b_id, b, pid)]
        evals += [
            {"request_id": a_id, "acceptable_prior_ids": [], "pair_id": pid, "type": typ, "role": "first"},
            {"request_id": b_id, "acceptable_prior_ids": [a_id] if reuse else [], "pair_id": pid, "type": typ, "role": "second"},
        ]
    return reqs, evals, counts


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="v1")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=None)
    ap.add_argument("--qqp-path", default=None, help="local QQP csv/tsv; default downloads GLUE QQP via `datasets`")
    ap.add_argument("--dev-pairs", type=int, default=12)
    ap.add_argument("--val-pairs", type=int, default=200)
    ap.add_argument("--test-pairs", type=int, default=300)
    ap.add_argument("--min-words", type=int, default=3)
    ap.add_argument("--max-words", type=int, default=60)
    ap.add_argument("--hard-jaccard", type=float, default=0.5,
                    help="word-overlap threshold that marks a 'different' pair as hard")
    a = ap.parse_args()
    out = Path(a.out or f"data/{a.version}")
    out.mkdir(parents=True, exist_ok=True)

    raw, source = load_qqp(a.qqp_path)
    df, steps = preprocess(raw, a.min_words, a.max_words)
    for s, n in steps:
        print(f"{n:>9,}  {s}")

    rng = random.Random(a.seed)
    rows = df.to_dict("records")
    for r in rows:
        r["jac"] = jaccard(r["n1"], r["n2"])
    rng.shuffle(rows)
    pools = {
        "dup": [r for r in rows if r["label"] == 1],
        "hard": [r for r in rows if r["label"] == 0 and r["jac"] >= a.hard_jaccard],
        "easy": [r for r in rows if r["label"] == 0 and r["jac"] < a.hard_jaccard],
    }
    pool_sizes = {k: len(v) for k, v in pools.items()}

    manifest = {
        "dataset_version": a.version, "seed": a.seed, "source": source,
        "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(), "pandas": pd.__version__,
        "cleaning_params": {"min_words": a.min_words, "max_words": a.max_words, "hard_jaccard": a.hard_jaccard},
        "cleaning_steps": [{"step": s, "rows": n} for s, n in steps],
        "pool_sizes_after_cleaning": pool_sizes,
        "pair_types": {
            "exact": "second request is the identical text of the first; acceptable = [first]",
            "paraphrase": "QQP label 1; acceptable = [first]",
            "different_hard": f"QQP label 0 with word-overlap Jaccard >= {a.hard_jaccard}; acceptable = []",
            "different_easy": f"QQP label 0 with word-overlap Jaccard < {a.hard_jaccard}; acceptable = []",
        },
        "splits": {}, "files": {},
    }
    norms = {}
    for name, n in (("dev", a.dev_pairs), ("val", a.val_pairs), ("test", a.test_pairs)):
        reqs, evals, counts = build_split(name, n, pools, rng)
        rp, ep = out / f"requests_{name}.csv", out / f"eval_{name}.jsonl"
        with open(rp, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["request_id", "prompt", "pair_id"])
            w.writerows(reqs)
        with open(ep, "w", encoding="utf-8", newline="\n") as f:
            for e in evals:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
        norms[name] = {norm(p) for _, p, _ in reqs}
        manifest["splits"][name] = {"pairs": n, "requests": len(reqs), "pairs_by_type": counts}
        manifest["files"][rp.name] = sha256(rp)
        manifest["files"][ep.name] = sha256(ep)

    leaks = {f"{x}&{y}": len(norms[x] & norms[y]) for x, y in (("dev", "val"), ("dev", "test"), ("val", "test"))}
    assert all(v == 0 for v in leaks.values()), f"normalized question text crosses splits: {leaks}"
    manifest["split_overlap_normalized_questions"] = leaks
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nWrote {out}/  (split leak check: {leaks})")


if __name__ == "__main__":
    main()
