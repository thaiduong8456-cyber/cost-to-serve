PY ?= python3
export PYTHONPATH := src

.PHONY: help data report summary tornado test clean

help:
	@echo "make data     generate the synthetic demo dataset"
	@echo "make report   build out/report.html (generates data if missing)"
	@echo "make summary  headline P&L and segments in the terminal"
	@echo "make tornado  one-way sensitivity in the terminal"
	@echo "make test     run the test suite"
	@echo "make clean    remove generated data and output"

data data/orders.csv data/customers.csv:
	$(PY) data/generate_demo.py --out data

report: data/orders.csv
	$(PY) -m costtoserve.cli report --out out/report.html

summary: data/orders.csv
	$(PY) -m costtoserve.cli summary

tornado: data/orders.csv
	$(PY) -m costtoserve.cli tornado

test:
	$(PY) -m pytest -q

clean:
	rm -rf out data/orders.csv data/customers.csv .pytest_cache
	find . -name __pycache__ -type d -exec rm -rf {} +
