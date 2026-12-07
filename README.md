# ScamSense

Scam-awareness training + AI-generated tests + verifiable proof-of-completion certificate. HackRift 2026.

See [SPEC.md](SPEC.md) for the full spec (single source of truth).

## Setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in values, never commit .env
uvicorn app.main:app --reload
```

## Run tests
```bash
pytest
```

## Deploy
TODO

## Demo link / test account
TODO
