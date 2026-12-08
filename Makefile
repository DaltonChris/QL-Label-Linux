PYTHON ?= python3

.PHONY: test installer screenshots appimage clean
test:
	$(PYTHON) -m pytest -q
installer:
	bash scripts/make_installer.sh
screenshots:
	$(PYTHON) scripts/make_screenshots.py
appimage:
	bash scripts/make_appimage.sh
clean:
	rm -rf dist build *.egg-info .pytest_cache
