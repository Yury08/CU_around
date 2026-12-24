.PHONY: check
check:
	python3 scripts/check.py
	bash -n scripts/github.sh
	git diff --check
