UV ?= uv
PORT ?= 8000
export OPENBLAS_NUM_THREADS := 1
export OMP_NUM_THREADS := 1
export MKL_NUM_THREADS := 1
export MPLCONFIGDIR := $(CURDIR)/.cache/matplotlib

.PHONY: all offline data results test demo verify-browser
.NOTPARALLEL:

all: data offline

offline: results test

data:
	$(UV) run --locked python scripts/fetch_data.py

results:
	$(UV) run --locked python scripts/analyze.py
	$(UV) run --locked python scripts/render.py

test:
	$(UV) run --locked python -m pytest -q

demo:
	$(UV) run --locked python -m http.server --bind 127.0.0.1 --directory docs $(PORT)

verify-browser:
	$(UV) run --locked --group browser python scripts/verify_browser.py
