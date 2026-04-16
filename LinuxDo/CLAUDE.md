# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a Python-based Linux.do forum monitoring tool that scrapes post titles, uses Google Gemini AI to analyze relevance, and sends notifications via WeChat Enterprise webhook. The project uses Playwright for web scraping with stealth capabilities and SQLite for data persistence.

## Essential Commands

### Setup and Installation
```bash
# Using Makefile (recommended)
make install

# Manual setup
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: . .venv/bin/activate
pip install -r requirements.txt
python -m playwright install
```

### Main Operations
```bash
# First-time login (opens browser for manual login)
python -m linuxdo.cli login
make login  # Alternative

# Run monitoring cycle
python -m linuxdo.cli run

# Start Web UI server (push notifications list)
python -m linuxdo.cli web
python -m linuxdo.cli web --port 8080 --host 0.0.0.0  # Custom port/host

# Health check and metrics
python -m linuxdo.cli health
make health  # Alternative

# Environment-specific runs
ENVIRONMENT=development python -m linuxdo.cli run
ENVIRONMENT=staging python -m linuxdo.cli run
ENVIRONMENT=production python -m linuxdo.cli run
```

### Docker Operations
```bash
# Development
make dev
make dev-logs

# Production
make prod
make prod-logs

# Manual Docker
docker-compose up --build
docker-compose -f docker-compose.dev.yml up --build
```

## Architecture

### Core Modules
- **`linuxdo.scraper`**: Playwright-based scraping with stealth, streaming processing, and validation
- **`linuxdo.analyzer`**: Google Gemini AI integration with batch processing, retries, and validation
- **`linuxdo.notifier`**: WeChat Enterprise webhook notifications with retry logic and structured logging
- **`linuxdo.storage`**: SQLite database with connection pooling, transactions, and batch operations
- **`linuxdo.cli`**: Main orchestration with comprehensive metrics, health checks, and error handling
- **`linuxdo.config`**: Multi-environment configuration with validation and type safety
- **`linuxdo.utils`**: Retry decorators, structured logging, and utility functions
- **`linuxdo.metrics`**: Performance metrics collection and health monitoring
- **`linuxdo.similarity`**: Title similarity detection and duplicate filtering
- **`linuxdo.validators`**: Input validation and sanitization utilities
- **`linuxdo.structured_logging`**: Structured logging with request tracing and context

### Data Flow
1. Scraper fetches post titles/URLs from linux.do homepage
2. New posts are stored in SQLite with "new" status
3. Analyzer processes titles via Gemini API for relevance scoring
4. Relevant posts (above threshold) trigger WeChat notifications
5. Post status updated to "notified" or "error"

### Database Schema
SQLite table `posts` with optimized indexes:
- `id`: Primary key
- `url`: Post URL (unique, validated)
- `title`: Post title (sanitized)
- `status`: One of "new", "notified", "filtered", "error"
- `created_at`: Timestamp (indexed)
- `processed_at`: Processing timestamp

**Indexes**: `idx_posts_status`, `idx_posts_created_at`

## Configuration

Key environment variables in `.env`:
- `GOOGLE_API_KEY`: Required for Gemini AI analysis
- `WECHAT_WEBHOOK`: Required for notifications
- `RELEVANCE_THRESHOLD`: Float 0.0-1.0 for scoring threshold
- `INTEREST_PROMPT`: Natural language description of interests
- `USER_DATA_DIR_PATH`: Browser persistent session directory
- `DB_PATH`: SQLite database file path
- `HEADLESS`: Browser headless mode (true/false)

## Development Notes

### Key Features
- **Multi-environment support**: dev/staging/production configurations
- **Connection pooling**: SQLite connection pool for better performance
- **Streaming processing**: Memory-efficient batch processing for large datasets
- **Retry mechanisms**: Exponential backoff for network calls and AI requests
- **Similarity detection**: Intelligent duplicate filtering using fuzzy matching
- **Structured logging**: JSON logging with request tracing and context
- **Comprehensive metrics**: Performance monitoring and health checks
- **Input validation**: Security-focused sanitization and validation
- **Docker optimization**: Multi-stage builds with security best practices

### Configuration Management
- Environment files: `.env.development`, `.env.staging`, `.env.production`
- Configuration validation with detailed error messages
- Type-safe configuration with dataclasses

### Monitoring & Operations
- Health check endpoint: `python -m linuxdo.cli health`
- Metrics collection with Prometheus-style data
- Structured logging with request ID tracing
- Container health checks and log aggregation

### Development Workflow
- Use `make dev` for development environment
- Use `make test` for configuration and health validation
- Use `make prod` for production deployment
- Docker Compose with log viewer and monitoring

### Entry Points
- Main CLI: `python -m linuxdo.cli` (uses `__main__.py` import)
- Health check: `python -m linuxdo.cli health`
- Interactive login: `python -m linuxdo.cli login`