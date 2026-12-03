.PHONY: setup test lint daily weekly results full app

setup:
	python -m pip install -r requirements.txt -r requirements-dev.txt

test:
	pytest -q

lint:
	ruff check pipeline app tests

daily:
	python -m pipeline.run_pipeline --mode daily

weekly:
	python -m pipeline.run_pipeline --mode weekly

results:
	python -m pipeline.run_pipeline --mode results

full:
	python -m pipeline.run_pipeline --mode full

app:
	streamlit run app/Home.py
