BLOOD ?= blood
.PHONY: build test image test-container

build:
	mkdir -p .blood
	$(BLOOD) pkg fetch
	$(BLOOD) build --release -o .blood/drip

test: build
	$(BLOOD) check
	$(BLOOD) lint
	python3 tests/worker.py

image: build
	docker compose build

test-container: image
	python3 tests/compose.py
