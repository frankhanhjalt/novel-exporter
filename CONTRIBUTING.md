# Contributing to Novel Exporter

Thank you for your interest in contributing to Novel Exporter!

## Getting Started

1. Fork the repository
2. Clone your fork:
   ```bash
   git clone https://github.com/yourusername/novel-exporter.git
   cd novel-exporter
   ```
3. Install development dependencies:
   ```bash
   pip install -e ".[dev]"
   ```
4. Create a branch for your changes:
   ```bash
   git checkout -b feature/your-feature-name
   ```

## Development Setup

```bash
# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install with dev dependencies
pip install -e ".[dev]"

# Copy environment template
cp .env.example .env
# Edit .env with your API keys for testing
```

## Code Style

This project uses:
- **Ruff** for linting and formatting
- **MyPy** for type checking

Run checks before committing:

```bash
# Linting
ruff check src/

# Type checking
mypy src/

# Format code
ruff format src/
```

## Running Tests

```bash
pytest
```

With coverage:

```bash
pytest --cov=novel_exporter
```

## Adding New Features

### Adding a New Parser/Scraper

1. Create a new file in `src/novel_exporter/parsers/`
2. Inherit from `BaseParser` in `parsers/base.py`
3. Implement the required methods
4. Register in `parsers/url_parser.py`

### Adding a New TTS Voice

Voices are defined by the DashScope API. Check `src/novel_exporter/tts/qwen_tts.py` for the voice list.

## Pull Request Process

1. Ensure your code passes all linting and tests
2. Update documentation if needed
3. Write a clear PR description explaining your changes
4. Link any related issues

## Reporting Issues

When reporting bugs, please include:
- Python version
- Operating system
- Steps to reproduce
- Error messages (if any)

## Code of Conduct

Be respectful and constructive in all interactions.
