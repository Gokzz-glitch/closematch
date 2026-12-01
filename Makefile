.PHONY: demo test eval bench docker-test fixtures

demo:            ## run locally (needs python3.10+ and tesseract-ocr)
	python3 -m pip install -q -r requirements.txt && python3 -m closematch serve --demo

test:
	python3 -m pytest -q

eval:            ## held-out 30-case receipt -> docs/EVIDENCE.md
	python3 -m closematch eval --out docs/EVIDENCE

bench:           ## run on the target machine, paste into README
	python3 -m closematch bench --out data/bench.json

docker-test:
	docker compose build && docker compose run --rm closematch python -m pytest -q

fixtures:
	python3 -m closematch fixtures --out data/fixtures
