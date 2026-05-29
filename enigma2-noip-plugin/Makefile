# Makefile — enigma2-noip-plugin
# Targets:
#   make test      — run desktop unit tests
#   make ipk       — build installable .ipk package
#   make locale    — regenerate .pot translation template
#   make clean     — remove build artefacts

VERSION ?= 1.0.0
PKG     := enigma2-plugin-extensions-noip
DIST    := dist
SRC     := src

.PHONY: all test ipk locale clean publish deploy icon

all: test ipk

test:
	python -m pytest tests/

ipk:
	VERSION=$(VERSION) sh ./build.sh

publish:
	VERSION=$(VERSION) sh ./publish.sh

deploy:
	VERSION=$(VERSION) sh ./deploy.sh

icon:
	@command -v convert >/dev/null 2>&1 || { echo "ImageMagick (convert) not installed"; exit 1; }
	@test -f kanasa-no-ip.png || { echo "kanasa-no-ip.png not found in repo root"; exit 1; }
	convert kanasa-no-ip.png -resize 100x40 -strip $(SRC)/icon.png
	@echo "Regenerated $(SRC)/icon.png from kanasa-no-ip.png"
	@ls -lh $(SRC)/icon.png

locale:
	@command -v xgettext >/dev/null 2>&1 || { echo "xgettext not installed"; exit 1; }
	xgettext -L Python --from-code=UTF-8 --keyword=_ \
		-o $(SRC)/locale/enigma2-noip-plugin.pot \
		$(shell find $(SRC) -name "*.py")
	@echo "wrote $(SRC)/locale/enigma2-noip-plugin.pot"

clean:
	rm -rf build/ $(DIST)/ .pytest_cache/ .ruff_cache/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.mo" -delete

