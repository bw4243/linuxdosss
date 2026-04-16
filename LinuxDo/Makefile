# LinuxDo Monitor Makefile

.PHONY: help install dev prod staging build build-arm build-multi clean logs health test arm-prod arm-dev

# Default target
help:
	@echo "LinuxDo Monitor Management Commands"
	@echo ""
	@echo "Setup Commands:"
	@echo "  install     Install dependencies and setup environment"
	@echo "  build       Build Docker image"
	@echo "  build-arm   Build ARM64 Docker image"
	@echo "  build-multi Build multi-architecture images (requires registry)"
	@echo ""
	@echo "Development Commands:"
	@echo "  dev         Run in development mode"
	@echo "  dev-logs    View development logs"
	@echo "  dev-shell   Open shell in development container"
	@echo ""
	@echo "Production Commands:"
	@echo "  prod        Run in production mode"
	@echo "  staging     Run in staging mode"
	@echo "  prod-logs   View production logs"
	@echo "  arm-prod    Run in ARM64 production mode"
	@echo "  arm-dev     Run in ARM64 development mode"
	@echo ""
	@echo "Utility Commands:"
	@echo "  health      Check system health"
	@echo "  login       Interactive login setup"
	@echo "  clean       Clean up containers and volumes"
	@echo "  test        Run health checks and validate configuration"

# Installation and setup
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

# Build Docker image
build:
	@echo "Building Docker image..."
	docker build -t linuxdo-monitor .

# Build ARM64 image locally
build-arm:
	@echo "Building ARM64 Docker image..."
	docker build --platform linux/arm64 -f Dockerfile.arm -t linuxdo-monitor:arm64 .

# Build multi-architecture image (requires Buildx and push to registry)
# Usage: make build-multi IMAGE=user/linuxdo-monitor:latest
build-multi:
	@echo "Building multi-architecture image (amd64, arm64) for $(IMAGE)"
	@if [ -z "$(IMAGE)" ]; then \
		echo "Please set IMAGE, e.g. IMAGE=user/linuxdo-monitor:latest"; \
		exit 1; \
	fi
	@if ! docker buildx version >/dev/null 2>&1; then \
		echo "docker buildx is required"; \
		exit 1; \
	fi
	docker buildx build --platform linux/amd64,linux/arm64 -t $(IMAGE) --push .

# Development environment
dev:
	@echo "Starting development environment..."
	docker-compose -f docker-compose.dev.yml up --build

dev-logs:
	@echo "Following development logs..."
	docker-compose -f docker-compose.dev.yml logs -f

dev-shell:
	@echo "Opening development shell..."
	docker-compose -f docker-compose.dev.yml exec linuxdo-monitor-dev /bin/bash

# Production environment
prod:
	@echo "Starting production environment..."
	docker-compose up --build -d
	@echo "Production services started. Use 'make prod-logs' to view logs."

staging:
	@echo "Starting staging environment..."
	ENVIRONMENT=staging docker-compose up --build -d
	@echo "Staging services started."

prod-logs:
	@echo "Following production logs..."
	docker-compose logs -f

# ARM64 compose (uses docker-compose.arm.yml)
arm-prod:
	@echo "Starting ARM64 production environment..."
	docker-compose -f docker-compose.arm.yml up --build -d
	@echo "ARM64 services started. Use 'docker-compose -f docker-compose.arm.yml logs -f' to view logs."

arm-dev:
	@echo "Starting ARM64 development environment..."
	docker-compose -f docker-compose.arm.yml up --build

# Utility commands
health:
	@echo "Checking system health..."
	@if command -v docker >/dev/null 2>&1; then \
		docker-compose exec linuxdo-monitor python -m linuxdo.cli health; \
	else \
		python -m linuxdo.cli health; \
	fi

login:
	@echo "Starting interactive login..."
	@if command -v docker >/dev/null 2>&1; then \
		docker-compose exec linuxdo-monitor python -m linuxdo.cli login; \
	else \
		python -m linuxdo.cli login; \
	fi

clean:
	@echo "Cleaning up containers and volumes..."
	docker-compose down -v
	docker-compose -f docker-compose.dev.yml down -v
	docker system prune -f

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
	black linuxdo/ tests/
	isort linuxdo/ tests/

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

# Monitor logs with filtering
logs-errors:
	@echo "Showing error logs..."
	docker-compose logs | grep -i error

logs-metrics:
	@echo "Showing metrics logs..."
	docker-compose logs | grep -i "metrics\|performance"

# Quick deployment
deploy: build prod
	@echo "Deployment complete!"

# Quick restart
restart:
	@echo "Restarting services..."
	docker-compose restart
