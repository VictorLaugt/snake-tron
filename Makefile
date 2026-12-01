EXEC_CMD=snaketron
PACKAGE_NAME=SnakeTron
PACKAGE_EGG=$(PACKAGE_NAME).egg-info
BUILD_DIR=build

all: run

$(PACKAGE_EGG):
	python -m pip install -e ".[dev]"

install: $(PACKAGE_EGG)

uninstall:
	python -m pip uninstall -y $(PACKAGE_NAME)
	rm -rf $(PACKAGE_EGG)
	rm -rf $(BUILD_DIR)

run: $(PACKAGE_EGG)
	$(EXEC_CMD)

clean:
	find -type d -name "__pycache__" -exec rm -rf {} +

.PHONY: all install uninstall run clean
