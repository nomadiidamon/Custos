@page contributing Contributing Guidelines

## Introduction

Thank you for your interest in contributing! This document outlines the guidelines and best practices for contributing to this project, which currently provides a Python implementation. A C++ implementation is not yet available.

### Code of Conduct

All contributors are expected to follow our [Code of Conduct](https://nomadiidamon.github.io/Custos/code_of_conduct.html).

## Repository Model

This repository separates **implementation** from **shared semantics and concepts**:

- **Shared concepts and semantics** live in [`docs/Concepts.md`](https://nomadiidamon.github.io/Custos/concepts.html) and [`docs/Semantics.md`](https://nomadiidamon.github.io/Custos/semantics.html). They define what the project is and the behavior every implementation must uphold.
- **Implementations** live in independent trees, each with its own idiomatic tooling:
  - [`cpp/`](https://github.com/nomadiidamon/Custos/tree/main/cpp) - not yet implemented.
  - [`python/`](https://github.com/nomadiidamon/Custos/tree/main/python) - packaged with [`python/pyproject.toml`](https://github.com/nomadiidamon/Custos/blob/main/python/pyproject.toml); source is under `python/src/` and tests under `python/tests/`.
- **Examples** mirror the language split under [`examples/`](https://github.com/nomadiidamon/Custos/tree/main/examples).

See [`docs/Architecture.md`](https://nomadiidamon.github.io/Custos/architecture.html) for the full layout.

### Ground Rules

- A change to behavior starts in [`docs/Semantics.md`](https://nomadiidamon.github.io/Custos/semantics.html) (or [`docs/Concepts.md`](https://nomadiidamon.github.io/Custos/concepts.html)), then is applied to every implementation. If you only touch one language, say so in your PR and open a follow-up issue for the other.
- Do not introduce cross-language build dependencies. Each language keeps its native tooling.
- Keep docs and examples in the matching language subtree.

## Getting Started

1. **Fork the Repository** using the "Fork" button on the repository page.
2. **Clone Your Fork**:
```bash
git clone --recursive https://github.com/nomadiidamon/Custos <desiredLocation>
```
3. **Set Up the Development Environment** for the language(s) you are working on (see below).
4. **Create a Branch** with a descriptive name for your feature or fix.
5. **Make Changes** following the coding standards and naming conventions below.
6. **Test Your Changes**: run existing tests and add new ones where needed.
7. **Commit** with clear, concise messages in small, focused commits.
8. **Push** to your fork.
9. **Open a Pull Request** describing the problem, the solution, and which implementations are affected.
10. **Address Feedback**: maintainers may request changes. Be open to feedback and responsive.
11. **Merge**: once approved, a maintainer will merge your changes.

## Development Setup

### C++

Not yet implemented.

### Python

Python 3.10 or newer is required. From the repository root, create a virtual environment in `python/`, then activate it:

```bash
cd python
python -m venv .venv
```

Activate the environment using the command for your shell:

```text
Windows PowerShell: .\.venv\Scripts\Activate.ps1
Windows Command Prompt: .venv\Scripts\activate.bat
macOS/Linux: source .venv/bin/activate
```

With the environment active and the working directory still set to `python/`,
check that pip is at least 21.3:

```bash
python -m pip --version
```

Python 3.10.0 can create environments with pip 21.2.3, which can fail during
editable installation. Upgrade pip in that case, or whenever its version is
older than 21.3. Newer Python installations may already have a suitable pip:

```bash
python -m pip install --upgrade "pip>=21.3"
```

Then install the package and run the test suite:

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

If `python -m pip` reports that pip is missing, run
`python -m ensurepip --upgrade` in the virtual environment first, then retry
the version check and upgrade if needed. Use `python -m pip`, rather than a
standalone `pip` command, to ensure the selected interpreter and installer
match. The project's build metadata cannot enforce the version of the pip
already invoking it.

The `dev` extra installs pytest 8.4.2. These commands use the package's
configured test discovery and do not install linters or formatters.

### Documentation

The documentation workflow builds HTML and a PDF with Doxygen on relevant pull
requests and pushes to `main`; only pushes and manual runs deploy GitHub Pages.
It checks required inputs, ASCII encoding, generated pages, documentation links,
example contents and the PDF. Doxygen requires a LaTeX toolchain to build the
PDF. From the repository root, run `doxygen Doxyfile`, then build the generated
PDF with `make -C docs/latex`.

Documented examples live under `examples/` and are included in
[`docs/Examples.md`](https://nomadiidamon.github.io/Custos/custos_examples.html)
through Doxygen's example path, rather than being parsed as implementation
source. When adding a documentation page, include it in `Doxyfile` and the
workflow's required-page checks as appropriate.

## Naming Conventions

### C++

- Snake_Case/snake_case/snake_Case is fine for private member or local variables.
- camelCase is fine for public member or local variables, although `Name` is preferred to something like `myName`.
- Functions should always be PascalCase - `DoThing()` - unless it is a variant - `DoThing_Internal()` - in which case Snake_Case is fine.

Examples:
- Class member variables (private): `m_name`, `m_array`, etc.
- Class member variables (public): `Name`, `myName`, `Length`, `applicationConfig`, etc.
- Class functions (private): `DoThing()`, `DoThing_Internal()`, etc.
- Class functions (public): `DoThing()`, `DoThingAgain()`, etc.
- Class static variables (private): `s_name`, `s_array`, etc.
- Class static variables (public): `sName`, `sArray`, etc.
- Boolean values: `bHasAccess`, `b_Access`, etc.

### Python

Follow [PEP 8](https://peps.python.org/pep-0008/):

- Modules and packages: `lower_snake_case` (short, no hyphens).
- Classes and exceptions: `PascalCase` (`CapWords`).
- Functions, methods, variables, and arguments: `snake_case`.
- Constants: `UPPER_SNAKE_CASE`.
- Non-public members and helpers: single leading underscore (`_internal_value`, `_do_thing()`).
- Name-mangled attributes: double leading underscore only when truly needed.
- Booleans: read as predicates (`is_valid`, `has_access`).
- Add type hints to public APIs and docstrings to public modules, classes, and functions.

### Cross-Language Parity

Equivalent public concepts should be recognizably the same across implementations (e.g. C++ `DoThing()` corresponds to Python `do_thing()`). Each language uses its own conventions rather than copying the other's.

## Coding Standards

- Follow the existing style of the language tree you are editing.
- Use clear, descriptive names.
- Comment only where the code cannot explain itself, such as complex logic or non-obvious constraints.
- Keep code modular and reusable; avoid duplication.
- Write unit tests for new features and bug fixes in each affected implementation.
- Ensure behavior matches [`docs/Semantics.md`](https://nomadiidamon.github.io/Custos/semantics.html).
- Update docs and examples when public behavior changes.
