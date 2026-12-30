#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for x in uv git docker; do command -v "$x" >/dev/null || { echo "Missing $x"; exit 1; }; done
docker info >/dev/null
git config user.name >/dev/null && git config user.email >/dev/null || { echo 'Set your Git name and email in WSL first'; exit 1; }
if [ ! -e ple ]; then
  git clone https://github.com/google-research/ple.git ple
  git -C ple checkout --detach 40357c967e22240509792623c54ffd4a61e044d3
fi
test -f ple/eval/run.py
echo "Using kit $(git -C ple rev-parse HEAD)"
if ! command -v harbor >/dev/null; then
  uv tool install harbor==0.20.0 --with websockets
  export PATH="$(uv tool dir --bin):$PATH"
fi
harbor --version | grep -F '0.20.0' || { echo 'PLE expects Harbor 0.20.0 with websockets'; exit 1; }
uv venv --allow-existing --python 3.12 .venv
uv pip install --python .venv/bin/python -r lab-requirements.txt -r entry/requirements.txt
.venv/bin/python -m unittest discover -s tests -v
echo 'No model calls made. Run .venv/bin/jupyter lab notebooks for the analysis.'
