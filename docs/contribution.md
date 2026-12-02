# Contributing to LedgerMind

Thank you for your interest in contributing to LeagerMind! We welcome contributions from developers who want to improve the project.

Please follow the guidelines below to maintain code quality and consistency.

## 1. Getting Started

### Prerequisites

Before contributing, make sure you have:

- Python (version specified in `pyproject.toml`)
- Git
- [uv](https://docs.astral.sh/uv/)

### Fork and Clone the Repository

1. Fork the repository on GitHub.
2. Clone your fork:

```bash
git clone https://github.com/isha31127/LedgerMind.git
cd LeagerMind
```

3. Add the original repository as the upstream remote:

```bash
git remote add upstream https://github.com/isha31127/LedgerMind.git
```

## 2. Setup Development Environment

We use `uv` for dependency management and virtual environment handling.

Sync project dependencies:

```bash
uv sync
```

Activate the virtual environment (optional):

**Windows PowerShell:**

```powershell
.venv\Scripts\Activate.ps1
```

**Linux/macOS:**

```bash
source .venv/bin/activate
```

Run the project using:

```bash
uv run python main.py
```

Replace `main.py` with the actual project entry point if different.

## 3. Branching Strategy

We follow a feature-based Git branching workflow.

| Branch | Purpose |
|---|---|
| `main` | Stable production code |
| `dev` | Development integration |
| `feature/*` | New features |
| `fix/*` | Bug fixes |
| `docs/*` | Documentation updates |


**Important:** Never push directly to `main` or `dev`.

## 4. Creating a New Branch

Always synchronize your local development branch before starting new work.

```bash
git switch dev
git pull upstream dev
```

Create a branch for your contribution:

```bash
git switch -c feature/your-feature-name
```

Example:

```bash
git switch -c feature/user-authentication
```

## 5. Development Guidelines

Please follow these coding standards:

- Follow PEP 8 conventions.
- Use meaningful variable and function names.
- Keep functions modular and reusable.
- Add comments where necessary.
- Handle exceptions appropriately.
- Avoid unnecessary dependencies.
- Write tests for new functionality.
- Do not commit API keys, passwords, or `.env` files.

### Dependency Management

Use `uv` to manage dependencies.

Add a production dependency:

```bash
uv add package-name
```

Add a development dependency:

```bash
uv add --dev package-name
```

Remove a dependency:

```bash
uv remove package-name
```

Do not manually modify dependency versions without updating the lockfile appropriately.

Always commit both `pyproject.toml` and `uv.lock` when dependency changes are made.

## 6. Commit Message Convention

We follow Conventional Commits.

Use the following format:

```text
<type>: <short description>
```

Examples:

```bash
git commit -m "feat: add user authentication"
git commit -m "fix: resolve login validation error"
git commit -m "docs: update installation guide"
git commit -m "refactor: improve agent workflow"
git commit -m "test: add authentication tests"
```

Common commit types:

| Type | Purpose |
|---|---|
| `feat` | New feature |
| `fix` | Bug fix |
| `docs` | Documentation |
| `refactor` | Code improvements |
| `test` | Adding or updating tests |
| `chore` | Maintenance tasks |

## 7. Testing Your Changes

Before submitting a Pull Request, ensure your changes work correctly.

Run tests:

```bash
uv run pytest
```

If the project uses a different testing framework or command, follow its existing configuration.

## 8. Submitting a Pull Request

After completing your changes:

1. Check your changes:

```bash
git status
git diff
```

2. Stage and commit:

```bash
git add .
git commit -m "feat: describe your contribution"
```

3. Push your feature branch to your fork:

```bash
git push origin feature/your-feature-name
```

4. Open a Pull Request on GitHub.

5. Set the target/base branch to `dev`, not `main`.

6. Provide a clear description of your changes and link the related issue.

7. Wait for review and address requested changes.

## 9. Pull Request Guidelines

Every Pull Request should include:

- A clear title.
- Description of the changes.
- Reason for the changes.
- Related issue number.
- Testing details.
- Screenshots or logs when relevant.

Example:

```text
## Description
Implemented user authentication.

## Changes
- Added login endpoint.
- Integrated JWT authentication.
- Added token validation.

## Related Issue
Closes #32

## Testing
- Tested valid credentials.
- Tested invalid credentials.
- Tested expired tokens.
```

## 10. Keeping Your Fork Updated

Before starting new work, synchronize your fork with the original repository:

```bash
git fetch upstream
git switch dev
git merge upstream/dev
git push origin dev
```

## 11. Reporting Bugs

When reporting a bug:

- Check whether the issue already exists.
- Explain the problem clearly.
- Provide steps to reproduce it.
- Include expected and actual behavior.
- Attach relevant error logs or screenshots.

## 12. Code of Conduct

Be respectful and professional when interacting with contributors.

We encourage constructive feedback, collaboration, and open communication.

---

Thank you for contributing to LeagerMind!
