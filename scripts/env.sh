# Shared environment for the mixed layout: code on /mnt/c, heavy files inside WSL.
# Usage: source scripts/env.sh
export PATH="$HOME/.local/bin:$PATH"
export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/english-tutor-backend"
export HF_HOME="$HOME/english-tutor-models/hf"
export WATCHFILES_FORCE_POLLING=true
ET_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export ET_ROOT
