# Contributing to OpenCord

Contributions are open to everyone. You do not need an invitation or prior
approval. Bug reports, documentation fixes, tests, and features are all welcome.

## Before you start

- Read the [README](README.md) and run the bot locally at least once.
- Search open issues before you file a new one.
- For a large change, open an issue first so the design can be discussed.

## Set up a development environment

1. Fork the repository and clone your fork.
2. Create a virtual environment and install the development dependencies.

   Windows:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   ```

   macOS and Linux:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -e ".[dev]"
   ```

3. Copy `.env.example` to `.env` and fill in your own values. Never commit
   `.env`.
4. Run the bot with `python -m opencord` and confirm it starts.

## Branch naming

Create a branch from `main`. Use a short, descriptive name:

```bash
git switch -c feature/short-name
git switch -c fix/short-name
```

## Make your change

- Keep the layer boundaries. Discord code stays in `client/`, rules stay in
  `service/`, and shared values stay in `common/`.
- Match the style of the surrounding code.
- Add or update tests for every behavior change.
- Keep each commit focused on one idea.

## Run the tests

Run the full suite before you open a pull request:

```bash
pytest tests/ -v
```

All tests must pass. If you add a new behavior, add a test that fails without
your change.

## Open a pull request

1. Push your branch to your fork.
2. Open a pull request against `main`.
3. Describe what changed and why. Link the related issue.
4. Confirm that `pytest tests/ -v` passes.
5. Respond to review comments. Push more commits to the same branch as needed.

A maintainer reviews the pull request. Small, focused pull requests are merged
faster than large ones.

## Report a bug

Open an issue with:

- What you expected to happen.
- What actually happened.
- The steps to reproduce it.
- Your operating system, Python version, and OpenCode version.
- The relevant log lines. Remove your bot token and other secrets first.

## Code of conduct

Be respectful and constructive. Discuss the code, not the person. Harassment and
personal attacks are not welcome.
