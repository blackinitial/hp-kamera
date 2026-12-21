PREFIX ?= $(HOME)/.local
PYTHON ?= python3

.PHONY: install uninstall run test check syntax desktop-validate clean

install:
	./install.sh

uninstall:
	./uninstall.sh

run:
	HP_KAMERA_BIN="$(CURDIR)/bin/hp-kamera" PYTHONPATH=src $(PYTHON) src/hp_kamera_app.py

test:
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

syntax:
	bash -n bin/hp-kamera install.sh uninstall.sh
	$(PYTHON) -m py_compile src/hp_kamera_ctl.py src/hp_kamera_prefs.py src/hp_kamera_preview.py src/hp_kamera_app.py

desktop-validate:
	desktop-file-validate data/hp-kamera.desktop data/hp-kamera-autostart.desktop

check: syntax test desktop-validate

clean:
	rm -rf src/__pycache__ tests/__pycache__ __pycache__ build dist *.egg-info
