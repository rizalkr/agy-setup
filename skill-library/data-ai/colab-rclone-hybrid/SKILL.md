---
name: colab-rclone-hybrid
description: >-
  Hybrid local-to-Google Colab workflow using local agy for coding, rclone
  (nalarsolusidigital:) for syncing code to Google Drive, and Colab terminal agy
  for GPU execution. Use when developing code locally to run on Colab GPUs,
  syncing src/ files to Drive via rclone, or preparing Colab runner notebooks
  and execution handoff prompts.
---

# Hybrid Local-to-Colab Workflow (`rclone` + Colab `agy`)

Keep all codebase edits, local tools, MCP servers, and custom skills on the local machine while offloading GPU/TPU execution to `agy` inside Google Colab's runtime terminal. Pair with `colab-jupyter-notebooks` for `.ipynb` token hygiene, PyTorch AMP/VRAM practices, and Drive persistence.

## 1. Directory & State Separation

- Keep business logic, training loops, and utilities in modular local `.py` files (e.g., `src/`, `configs/`, `requirements.txt`).
- Keep Colab notebooks thin (e.g., `notebooks/runner.ipynb` for Drive mount and environment setup) so code never needs manual editing inside Colab cells.
- **Never** `rclone sync` the project root into a Drive folder that stores datasets, model checkpoints, or outputs. Sync only dedicated code subdirectories (e.g., `nalarsolusidigital:colab-workspace/<project>/src`) so `rclone sync` cannot delete Colab-generated artifacts.
- Keep a single source of truth: edit code locally and push via `rclone`. If an emergency hotfix is made in Colab, pull it back with `rclone copy` before resuming local edits.

## 2. Pre-Flight & Safe `rclone` Sync

1. Verify the configured Drive remote before syncing (`rclone listremotes --long` -> confirm `nalarsolusidigital: drive`, or confirm target remote with the user if multiple exist).
2. Preview deletions/updates with `--dry-run` on initial sync or after refactors:
   ```bash
   rclone sync ./src nalarsolusidigital:colab-workspace/<project>/src \
     --exclude "__pycache__/**" --exclude "*.pyc" --exclude ".venv/**" --exclude ".git/**" \
     --dry-run
   ```
3. Run the sync with progress:
   ```bash
   rclone sync ./src nalarsolusidigital:colab-workspace/<project>/src \
     --exclude "__pycache__/**" --exclude "*.pyc" --exclude ".venv/**" --exclude ".git/**" \
     --progress
   ```
4. For single-file uploads without deletion risk, prefer `rclone copy <file> nalarsolusidigital:colab-workspace/<project>/src/`.

## 3. Thin Colab Runner Setup

In Google Colab, keep a minimal `runner.ipynb` (or run directly from Colab Terminal):
- **Mount Drive & inspect hardware**:
  ```python
  from google.colab import drive
  drive.mount("/content/drive")
  ```
  ```bash
  nvidia-smi
  cd /content/drive/MyDrive/colab-workspace/<project>
  ```
- Install pinned dependencies quietly (`%pip install -q -r requirements.txt`) when starting a fresh runtime.

## 4. Colab Terminal `agy` Handoff

After `rclone sync` finishes locally:
1. Instruct the user to open **Terminal** in Colab (or `Ctrl+Shift+P` -> **Antigravity CLI**) and run `agy`.
2. **Drive FUSE sync caveat:** `/content/drive/MyDrive/...` can lag by a few seconds after a local `rclone` upload. Remind the Colab `agy` session to verify the updated file timestamp or diff before executing.
3. Provide a concise, copy-ready handoff prompt for the Colab `agy` session containing:
   - Target Drive path (`/content/drive/MyDrive/colab-workspace/<project>`)
   - Exact command to run (e.g., `python src/main.py` or `pytest`)
   - Output/checkpoint path to preserve in Drive and what error/metrics to report back
