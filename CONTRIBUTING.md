# Contributing to ClipCrop

Start from a fresh source checkout. Python 3.11 or newer runs the CLI. The optional dashboard build also needs a supported Node.js version.

```text
python -m pip install -e ".[api,dev]"
python -m creatoros workspace init
python -m creatoros doctor
python -m pytest -q
npm --prefix dashboard/web ci
npm --prefix dashboard/web run build
```

Use a virtual environment. Run `workspace init` once in a fresh checkout to copy the public defaults into a local `config.json`. When trying sample data, use `python -m creatoros demo load` in a separate workspace.

- Keep changes focused. Include what changed, which workflow it affects, and the commands you tested.
- Reuse the schema and storage services for data mutations. Keep Python and JavaScript setup independent of any model provider.
- Use synthetic fixtures in tests and screenshots. Share sanitized reproductions and keep your live config, data, logs, and assets out of the contribution.
- For UI changes, check keyboard navigation and a narrow viewport. For persisted changes, test against an isolated workspace.

See the [architecture](docs/ARCHITECTURE.md), [authorization model](docs/AUTHORIZATION.md), and [security reporting instructions](SECURITY.md).
