PY := .venv/bin/python

.PHONY: setup harvest api-only files-only force verify clean

setup:
	uv venv .venv --python 3.12
	uv pip install --python .venv/bin/python -e .
	PLAYWRIGHT_BROWSERS_PATH=$$HOME/.cache/ms-playwright .venv/bin/playwright install chromium

harvest:
	$(PY) -m iiag_clawbot

files-only:
	$(PY) -m iiag_clawbot --no-api

api-only:
	$(PY) -m iiag_clawbot --api-only

force:
	$(PY) -m iiag_clawbot --force

clean:
	rm -rf data/raw data/extracted data/api data/manifest.json data/clawbot.log
