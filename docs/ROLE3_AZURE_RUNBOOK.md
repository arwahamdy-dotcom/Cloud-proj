# Role 3 - Final semantic_cache run on the Azure VM (step by step)

**Status: NOT executed.** Nothing in this file is a result. It is the checklist for the person who has SSH access to the VM.

The team deployed on **Azure** (approved by the instructor), not on AWS. Where the older Role 3 documents say AWS / EC2 / S3, read Azure VM / Azure Blob Storage. The facts below come from Role 4's reference PDF and screenshots (`Role4_Azure_to_AWS_Reference.pdf`); they were **not** independently checked.

| Item | Value (from Role 4's material) |
|---|---|
| VM | `vm-semantic-cache`, Ubuntu 24.04, size `Standard_D2s_v5` (2 vCPU, 8 GiB), region `swedencentral`, resource group `RG-SEMANTIC-CACHE` |
| Services on the VM | `ollama` (qwen2.5:1.5b) and `semantic-cache-api`, both systemd services |
| Storage | account `semanticcachedata2026`, private container `semantic-cache-logs` |
| Upload permission | VM system-assigned managed identity with *Storage Blob Data Contributor* (no keys needed) |
| Not known to Role 3 | VM user name, SSH key, current public IP, project folder and virtual-environment path on the VM, the Git commit Role 2 used for the baselines. **Ask Role 4 / Role 2.** |

## What must be true before you start
1. Role 2 finished the `no_cache` and `exact_match` runs on `data/v1/requests_test.csv` (600 requests) and tells you their **Git commit** (the semantic run must use the same one).
2. The threshold is 0.96 (Role 1's message of 19 Dec says it is agreed). Do **not** change it after the run starts.
3. Nobody else is sending requests to the VM during the run (it would add noise to the latency).

## Steps (on your laptop, then on the VM)
1. **Connect:** `ssh -i <path-to-key> <user>@<VM-public-IP>` (PowerShell has `ssh`). If it times out, the network security group probably does not allow your IP: ask Role 4.
2. **Check Ollama and the model:**
   ```bash
   systemctl status ollama --no-pager
   curl -s http://127.0.0.1:11434/api/tags
   ```
   The answer must list `qwen2.5:1.5b`.
3. **Get the reviewed code** (go to the project folder first, activate its virtual environment):
   ```bash
   git fetch origin
   git checkout main
   git pull --ff-only
   git log -1 --oneline            # compare with the commit Role 2 used for the baselines
   git status                      # must say "nothing to commit" for tracked files
   pip install -r requirements.txt # only if packages are missing
   ```
4. **Stop the service that normally answers on port 8000.** The final run must use a fresh server with an empty cache that the script starts itself; the script refuses to run if something already answers on port 8000.
   ```bash
   sudo systemctl stop semantic-cache-api
   ```
5. **Run the final experiment inside `tmux`** (so an SSH disconnect does not kill it):
   ```bash
   tmux new -s final
   bash scripts/run_final_semantic.sh azure swedencentral Standard_D2s_v5 \
     https://semanticcachedata2026.blob.core.windows.net/semantic-cache-logs/semantic_cache.jsonl
   ```
   Re-attach later with `tmux attach -t final`. Expect roughly 2-4 hours (about 80% of the requests need a Qwen call of 10-30 s on CPU; this is an estimate from the local runs, not a measurement on the VM).
6. **What success looks like:** three lines ending in `OK` (model, revision, threshold), then `Wrote 600 records ... (0 failed).`, then `Done.`. Files: `logs/semantic_cache.jsonl`, `logs/semantic_cache.answers.jsonl`, `logs/semantic_cache_metadata.json`.
   **If it stops with `FINAL RUN FAILED: ...`** it wrote no metadata and uploaded nothing: read the message, fix the cause, move the old files from `logs/` away (the script will not overwrite evidence) and run again. A failed attempt is not a result.
7. **Start the service again:** `sudo systemctl start semantic-cache-api`
8. **Check the metadata** (`cat logs/semantic_cache_metadata.json`): `request_count` 600, `successful_requests` 600, `failed_requests` 0, `embedding_revision` `c9745ed1d9f207416be6d2e6f8de32d1f16199bf`, `similarity_threshold` 0.96, `cloud_provider` azure, `git_commit` equal to Role 2's commit.
9. **Give the files to Role 1:** they are in the blob container (`semantic_cache.jsonl`, `semantic_cache_metadata.json`) and on the VM. To copy them to your laptop: `scp <user>@<VM-IP>:<project-folder>/logs/semantic_cache*.json* .`
10. **Tell the team** (only if steps 6 and 8 are true): "Role 3 final run completed: 600/600 requests, 0 failed, threshold 0.96, commit <sha>."

## After the run (Role 3 laptop)
```bash
python scripts/score.py --eval data/v1/eval_test.jsonl --requests data/v1/requests_test.csv --manifest data/v1/manifest.json --run semantic_cache=logs/semantic_cache.jsonl --out results/final_semantic_only
python scripts/error_analysis.py --per-request results/final_semantic_only/per_request_semantic_cache.csv --threshold 0.96 --dataset-label "HELD-OUT TEST v1 (600 requests), Azure VM" --answers logs/semantic_cache.answers.jsonl --out docs/ROLE3_ERROR_ANALYSIS_HELDOUT.md
```
Role 1 produces the official three-way table and graphs. Do not edit the threshold or the frozen config after looking at these results.

## What was and was not verified
* The **script** was dry-run with a fake LLM and fake `az`/`aws` commands (`tests/dry_run_final_script.sh`, 31 checks, `logs/final_script_dry_run.txt`). The real `az storage blob upload` command was **not** tested against Azure.
* The **VM** was not touched by Role 3: no SSH access, nothing was run on Azure.
* Role 4's note says the blob upload so far was done manually with the Azure CLI and that the application does not write to Blob Storage itself; this script uploads the two result files with the same CLI and identity.
