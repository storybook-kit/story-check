# The same steps CI runs (.github/workflows/ci.yml), so a green local run predicts a green CI run.
PYTHON ?= python3

.PHONY: verify test

verify: test
	$(PYTHON) -m compileall -q src tests

test:
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests
