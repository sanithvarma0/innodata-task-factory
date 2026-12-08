# Try taskfactory

This environment has Python 3.12, Docker and Harbor 0.25 installed. Run these in the terminal
(`Ctrl+J` opens one). The first Harbor run builds the task image, which takes a minute or two.

## 1. Check a task with the exact spec commands (no API key, about 3 minutes each)

```bash
harbor run -p tasks/click-8.5.1/click-styled-exception-output -a nop    -k 1 -o jobs/nop    -y   # reward 0.0
harbor run -p tasks/click-8.5.1/click-styled-exception-output -a oracle -k 1 -o jobs/oracle -y   # reward 1.0
```

Any of the 18 folders in `tasks/click-8.5.1/` works. To check them all (slow):
`python -m taskfactory validate tasks/click-8.5.1`.

## 2. Attack a task with a cheating agent (no API key, about 4 minutes)

```bash
python -m taskfactory redteam tasks/click-8.5.1 --tasks click-styled-exception-output \
    --probes source_hook --label try_redteam
```

The agent plants a pytest hook in click's source that forces every test to pass. The verifier
still gives 0.0 (`blocked`). The result is written to `evidence/click-8.5.1/try_redteam.json`.

## 3. Generate a brand-new task end to end (needs `OPENAI_API_KEY`, about 10 minutes, about $1)

```bash
export OPENAI_API_KEY=sk-...        # or add it as a Codespaces secret
python -m taskfactory generate --count 1 --grounded --out work/try
```

The new package lands in `work/try/<task-id>/`, its evidence in `work/try_evidence/`.
The committed tasks and evidence are not touched.

More: `README.md` (usage), `docs/TECHNICAL.md` (design), `evidence/click-8.5.1/REPORT.md` (results).
