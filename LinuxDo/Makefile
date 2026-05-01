# LinuxDo Monitor Makefile

.PHONY: help install install-dev setup health login test test-cov test-integration lint format validate system-test clean

help:
	@echo "LinuxDo Monitor Management Commands"
	@echo ""
	@echo "Setup Commands:"
	@echo "  install     Install dependencies and create a local venv"
	@echo "  install-dev Install development dependencies"
	@echo "  setup       Run the interactive setup wizard"
	@echo ""
	@echo "Utility Commands:"
	@echo "  health      Check system health"
	@echo "  login       Interactive login setup"
	@echo "  validate    Validate configuration"
	@echo "  clean       Show local cleanup status"
	@echo ""
	@echo "Test Commands:"
	@echo "  test            Run tests"
	@echo "  test-cov        Run tests with coverage"
	@echo "  test-integration Run integration tests"
	@echo ""
	@echo "Code Quality Commands:"
	@echo "  lint       Run code quality checks"
	@echo "  format     Format code"
	@echo "  system-test Run basic end-to-end local checks"

install:
	@echo "Installing dependencies..."
	python -m venv .venv
	.venv/bin/pip install -r requirements.txt
	.venv/bin/playwright install
	@echo "Setup complete! Run 'make setup' to configure your settings."

install-dev:
	@echo "Installing development dependencies..."
	python -m venv .venv
	.venv/bin/pip install -r requirements-dev.txt
	.venv/bin/playwright install
	.venv/bin/pre-commit install
	@echo "Development setup complete!"

setup:
	@echo "Running interactive setup wizard..."
	python -m linuxdo.cli setup

health:
	@echo "Checking system health..."
	python -m linuxdo.cli health

login:
	@echo "Starting interactive login..."
	python -m linuxdo.cli login

clean:
	@echo "No deployment artifacts remain; nothing to clean."

test:
	@echo "Running tests..."
	pytest

test-cov:
	@echo "Running tests with coverage..."
	pytest --cov=linuxdo --cov-report=html --cov-report=term-missing

test-integration:
	@echo "Running integration tests..."
	pytest -m integration

lint:
	@echo "Running code quality checks..."
	black --check linuxdo/
	isort --check-only linuxdo/
	flake8 linuxdo/
	mypy linuxdo/

format:
	@echo "Formatting code..."
	black linuxdo/
	isort linuxdo/

validate:
	@echo "Validating configuration..."
	python -m linuxdo.cli validate

system-test:
	@echo "Running system tests..."
	@echo "1. Testing configuration validation..."
	@python -m linuxdo.cli validate
	@echo "2. Testing health check..."
	@python -m linuxdo.cli health
	@echo "3. Testing database connection..."
	@python -c "from linuxdo.storage import init_db; init_db(); print('Database OK')"
	@echo "All system tests passed!"
