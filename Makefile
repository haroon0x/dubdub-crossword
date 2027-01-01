.PHONY: test validate-sample llm viewer loop ablation final validate-all

test:
	python3 -m pytest -q tests

validate-sample:
	python3 run.py validate examples/sample_puzzle.json

viewer:
	python3 run.py viewer

llm:
	python3 run.py llm

loop:
	python3 run.py loop

ablation:
	python3 run.py ablation

final:
	python3 run.py final

validate-all:
	python3 check_puzzle.py submission/final-1.json submission/final-2.json submission/final-3.json
