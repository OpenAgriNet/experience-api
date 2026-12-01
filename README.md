# experience-api

[![codecov](https://codecov.io/gh/OpenAgriNet/experience-api/graph/badge.svg?token=f0PYgnH6iO)](https://codecov.io/gh/OpenAgriNet/experience-api)
[![Security](https://github.com/OpenAgriNet/experience-api/actions/workflows/security.yml/badge.svg?branch=main)](https://github.com/OpenAgriNet/experience-api/actions/workflows/security.yml)

The Experience API sits between the OpenAgriNet web client and the Decision
Support System (DSS). The client sends a chat turn; the API builds a DSS
request, calls the DSS, and streams the answer back.

## Run it

Needs [uv](https://docs.astral.sh/uv/). It installs Python 3.13 itself.

```bash
uv sync
cp .env.example .env    # once: a local sender id, which the API needs to start
uv run uvicorn --factory experience_api.app:create_app --port 8078
```

The API listens on `http://localhost:8078`.

| Path | What |
|---|---|
| `POST /v1/chat` | One chat turn, [contract](./docs/api-contracts/api-contract.md) §4–§6 |
| `GET /healthz` | `{"status": "ok"}` when the process is up. For Docker and the proxy |
| `GET /docs` | The interactive OpenAPI page |

Every turn goes to the DSS at `EXPERIENCE_API_DSS_BASE_URL`, so run a DSS
first. There is no stand-in: with no DSS, a turn fails.

| Variable | Default | What |
|---|---|---|
| `EXPERIENCE_API_SENDER_ID` | none, required | The network participant this deployment serves. Sent to the DSS as `senderId` |
| `EXPERIENCE_API_DSS_BASE_URL` | `http://localhost:8077` | Where the DSS listens |
| `EXPERIENCE_API_CHANNEL` | `web` | The channel for a chat whose client sends none |
| `EXPERIENCE_API_MAX_CHARACTERS` | `1200` | The longest answer to ask the DSS for |

Each can also be set in `.env`; a real environment variable wins over it.

A missing sender id, or a bad channel or length, stops the API from
starting; a wrong DSS URL
fails the first turn, like a DSS that is down. Errors from the DSS itself (it being
down, busy, or refusing the request) come back as a plain `500` for now.

```bash
curl -i http://localhost:8078/healthz
```

Add `--reload` to restart on every file change while developing.

### With Docker

```bash
docker compose up --build        # add -d to run it in the background
docker compose down
```

Same port, and the sender id from `.env`. It calls a DSS on the host's port
8077; set `EXPERIENCE_API_DSS_BASE_URL` for another. The other variables pass
through too. Set `EXPERIENCE_API_HOST_PORT` to publish on another port. The container
reports healthy once `/healthz` answers.

### The published image

CI publishes an image on every push to `main` and every release tag, once
every check passes. It can also be run by hand from the Actions tab, for any
branch; only `main` moves `latest`.

```bash
docker pull ghcr.io/openagrinet/experience-api:latest   # or :main, :v1.2.0, :<commit>
```

### Try a chat turn

```bash
cat > request.json <<'JSON'
{
  "sessionId": "68a3872f-3f0d-4cf6-99a3-a350132a0080",
  "messageId": "1ab38d6c-6fdb-4849-8ea1-da5e80a8687c",
  "query": "And what about tomorrow?",
  "history": [],
  "language": { "source": "en", "target": "en" }
}
JSON

# Streamed: started, delta..., completed
curl -N -H 'Accept: text/event-stream' -H 'Content-Type: application/json' \
     -d @request.json http://localhost:8078/v1/chat

# One JSON answer
curl -H 'Content-Type: application/json' -d @request.json http://localhost:8078/v1/chat
```

A body that breaks the contract's rules gets FastAPI's default `422` for now
(contract §6.1).

## Check it

```bash
uv run ruff check . && uv run ruff format --check .   # lint, format
uv run pyright                                        # types
uv run vulture                                        # dead code
uv run pytest                                         # tests, with coverage
```

Once per clone, install the git hooks. Lint, types and dead code run on every
commit; the test suite runs before every push. CI runs the same checks, so
`--no-verify` only moves a failure later.

```bash
uv run pre-commit install --hook-type pre-commit --hook-type pre-push
```

## Docs

- [`docs/api-contracts/api-contract.md`](./docs/api-contracts/api-contract.md): the contract the web client builds against
- [`docs/ADR/`](./docs/ADR): accepted decisions; ADR-0001 is the architecture
- [`CLAUDE.md`](./CLAUDE.md): layout, stack, test tiers
- [`CONVENTIONS.md`](./CONVENTIONS.md): naming, commits, PRs



## License

Copyright (c) Centre for Open Societal Systems (COSS).

This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
See LICENSE for the full text.
