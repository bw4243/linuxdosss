# Contributing to LinuxDo Monitor

Thank you for your interest in contributing to LinuxDo Monitor! This document provides guidelines and information for contributors.

## Development Setup

### Prerequisites
- Python 3.11 or higher
- Git
- Docker (optional, for containerized development)

### Local Development Setup

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd linuxdo-monitor
   ```

2. **Create virtual environment**
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -e ".[dev]"
   playwright install
   ```

4. **Install pre-commit hooks**
   ```bash
   pre-commit install
   ```

5. **Run setup wizard**
   ```bash
   python -m linuxdo.setup_wizard
   ```

### Development Workflow

1. **Create a feature branch**
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Make your changes**
   - Write code following the project style
   - Add tests for new functionality
   - Update documentation as needed

3. **Run tests and checks**
   ```bash
   # Run tests
   pytest

   # Run type checking
   mypy linuxdo/

   # Run linting
   flake8 linuxdo/

   # Format code
   black linuxdo/
   isort linuxdo/
   ```

4. **Commit your changes**
   ```bash
   git add .
   git commit -m "feat: add your feature description"
   ```

5. **Push and create pull request**
   ```bash
   git push origin feature/your-feature-name
   ```

## Code Style

### Python Code Style
- Follow PEP 8 guidelines
- Use Black for code formatting (line length: 100)
- Use isort for import sorting
- Use type hints for all functions and methods
- Write docstrings for all public functions and classes

### Commit Message Format
Follow conventional commits format:
- `feat:` for new features
- `fix:` for bug fixes
- `docs:` for documentation changes
- `test:` for test additions/changes
- `refactor:` for code refactoring
- `perf:` for performance improvements
- `chore:` for maintenance tasks

### Example:
```
feat: add similarity threshold configuration

- Add SIMILARITY_THRESHOLD environment variable
- Update similarity detector to use configurable threshold
- Add validation for threshold range (0.0-1.0)
```

## Testing

### Running Tests
```bash
# Run all tests
pytest

# Run specific test file
pytest tests/test_validators.py

# Run with coverage
pytest --cov=linuxdo --cov-report=html

# Run only unit tests
pytest -m unit

# Run only integration tests  
pytest -m integration
```

### Writing Tests
- Write unit tests for all new functions
- Use descriptive test names
- Group related tests in classes
- Mock external dependencies
- Test both success and failure cases

### Test Structure
```python
class TestYourFeature:
    """Test your feature functionality."""
    
    def test_success_case(self):
        """Test successful operation."""
        # Arrange
        input_data = "test input"
        
        # Act
        result = your_function(input_data)
        
        # Assert
        assert result == expected_output
    
    def test_error_case(self):
        """Test error handling."""
        with pytest.raises(ExpectedError):
            your_function(invalid_input)
```

## Architecture Guidelines

### Project Structure
```
linuxdo/
├── __init__.py
├── cli.py              # Command-line interface
├── config.py           # Configuration management
├── scraper.py          # Web scraping logic
├── analyzer.py         # AI analysis
├── notifier.py         # Notifications
├── storage.py          # Database operations
├── validators.py       # Input validation
├── utils.py            # Utility functions
├── metrics.py          # Performance monitoring
├── similarity.py       # Duplicate detection
├── structured_logging.py # Logging setup
├── alerting.py         # Alert management
├── config_validator.py # Configuration validation
└── setup_wizard.py     # Interactive setup
```

### Design Principles
1. **Single Responsibility**: Each module has one clear purpose
2. **Dependency Injection**: Use configuration objects, avoid globals
3. **Error Handling**: Explicit error handling with proper logging
4. **Testability**: Write testable code with clear interfaces
5. **Performance**: Consider memory usage and processing time
6. **Security**: Validate all inputs, sanitize outputs

### Adding New Features

1. **Configuration**: Add new settings to `config.py` and `.env.example`
2. **Validation**: Add input validation to `validators.py`
3. **Core Logic**: Implement in appropriate module
4. **Tests**: Add comprehensive tests
5. **Documentation**: Update README and docstrings
6. **CLI**: Add CLI commands if needed

## Security Guidelines

### Sensitive Data
- Never commit API keys, passwords, or secrets
- Use environment variables for configuration
- Sanitize log messages to prevent information leakage
- Validate all user inputs

### Dependencies
- Keep dependencies up to date
- Review security advisories
- Use minimal required permissions
- Prefer well-maintained packages

## Performance Guidelines

### Memory Usage
- Use generators for large datasets
- Implement proper cleanup in finally blocks
- Monitor memory usage in long-running processes
- Use connection pooling for database operations

### Processing Efficiency
- Batch operations when possible
- Use async/await for I/O operations
- Implement proper retry logic with backoff
- Cache expensive computations

## Documentation

### Code Documentation
- Write clear docstrings for all public APIs
- Include parameter types and return values
- Provide usage examples for complex functions
- Document any side effects or requirements

### User Documentation
- Update README.md for user-facing changes
- Add configuration examples
- Document troubleshooting steps
- Include deployment instructions

## Release Process

### Version Numbering
Follow semantic versioning (SemVer):
- MAJOR: Breaking changes
- MINOR: New features (backward compatible)
- PATCH: Bug fixes (backward compatible)

### Release Checklist
1. Update version in `pyproject.toml`
2. Update CHANGELOG.md
3. Run full test suite
4. Build and test Docker images
5. Create release tag
6. Update documentation

## Getting Help

### Resources
- Project README: Basic usage and setup
- Code comments: Implementation details
- Tests: Usage examples
- Issues: Known problems and discussions

### Communication
- Create GitHub issues for bugs and feature requests
- Use descriptive titles and provide context
- Include steps to reproduce for bugs
- Provide use cases for feature requests

## Code Review Guidelines

### For Authors
- Keep changes focused and atomic
- Write clear commit messages
- Add tests for new functionality
- Update documentation as needed
- Respond to feedback promptly

### For Reviewers
- Be constructive and specific
- Focus on code quality and maintainability
- Check for security issues
- Verify tests cover the changes
- Approve when ready

Thank you for contributing to LinuxDo Monitor!