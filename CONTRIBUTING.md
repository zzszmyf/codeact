# Contributing to CodeAct

Thank you for your interest in contributing to CodeAct! We welcome contributions
from the community and are pleased to have you join us.

## Getting Started

1. Fork the repository on GitHub.
2. Clone your fork locally:
   ```bash
   git clone https://github.com/YOUR_USERNAME/codeact.git
   cd codeact
   ```
3. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   pip install -e ".[dev]"
   ```

## Development Workflow

1. Create a new branch for your feature or bug fix:
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. Make your changes and add tests.

3. Run the test suite:
   ```bash
   pytest
   ```

4. Ensure your code follows the project's style (we use standard Python PEP 8).

5. Commit your changes with a clear commit message.

6. Push to your fork and open a Pull Request.

## Code Style

- Follow [PEP 8](https://pep8.org/) guidelines.
- Use type hints where appropriate.
- Write docstrings for all public functions and classes.
- Keep functions focused and modular.

## Testing

- All new features should include tests.
- All bug fixes should include a regression test.
- Run `pytest` before submitting a PR.

## Reporting Issues

If you find a bug or have a feature request, please open an issue on GitHub with:

- A clear title and description
- Steps to reproduce (for bugs)
- Expected vs actual behavior
- Your environment (Python version, OS, etc.)

## License

By contributing to CodeAct, you agree that your contributions will be licensed
under the Apache License 2.0.
