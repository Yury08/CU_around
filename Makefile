.PHONY: check
check:
	python3 scripts/check.py
	bash -n scripts/github.sh
	bash -n scripts/push-branch.sh
	git diff --check
	git diff --cached --check
