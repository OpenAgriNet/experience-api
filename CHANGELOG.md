# Changelog

All notable changes to this project are recorded here, in the format of
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow
`MAJOR.MINOR.PATCH`, as `CONVENTIONS.md` sets out.

## [Unreleased]

### Removed
- `EXPERIENCE_API_DSS_MODE` and the fake DSS mode. The API always calls the DSS; the fake is now a test double only.

### Added
- A form field may have `kind: "date"`: a date, sent back as `YYYY-MM-DD`. It passes through unchanged (DSS ADR-0027).
- A form's buttons (`actions`, such as Resend OTP) reach the client; a pressed button is the `form` sent back with `action` set, and goes to the DSS unchanged.
- A filled form sent back as `content` in place of `query`, passed to the DSS; a `form_error` item in the answer hands it back.
- A `form` item in the answer: a form the DSS offers reaches the client instead of being dropped.
- CI publishes the image to `ghcr.io/openagrinet/experience-api` from main and release tags.
- `EXPERIENCE_API_DSS_MODE=http` calls the real DSS: the §7 request, its event stream read leniently.
- A Dockerfile and a compose file that run the API with a healthcheck.
- `POST /v1/chat`: SSE or JSON by `Accept`, answered by a fake DSS for now.
- The repo skeleton: uv, ruff, pyright, vulture, pytest, pre-commit and CI.
- `create_app()`, the composition root.
- `GET /healthz`, for Docker and the front proxy.
- A test that enforces the architecture's dependency rule.
- ADR-0001, the architecture; the API contract, now owned here.
- `CLAUDE.md` and `CONVENTIONS.md`.
