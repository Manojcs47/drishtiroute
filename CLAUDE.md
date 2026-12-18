# CLAUDE.md — DrishtiRoute

## Objective

Build **DrishtiRoute** for WeMakeDevs × AWS Winter Hacks. It is a stateless web tool that compares departure times for a preset north-Indian intercity drive by **modelled low-visibility burden** along a real road route. It includes a 0.8× / 1.0× / 1.2× travel-time stress test, an explicit selection or abstention rule, and full provenance.

- **Signature feature:** the Fog Exposure Frontier.
- **Deadline:** internal hard stop is **Sun 20 Dec 2026, 20:00 IST**. Check [TASKS.md](TASKS.md) for the current milestone before starting work.
- **Docs are the source of truth.** If the code and the docs disagree, fix one of them deliberately and record the change in the TASKS.md decisions log.

| Need | Read |
| --- | --- |
| Why this project, and the corrections to RESEARCH.md | [docs/01](docs/01-project-selection.md) |
| Scope, P0 and P1 lists, cut order | [docs/02](docs/02-product-specification.md) |
| Requirements FR / NFR and the traceability matrix | [docs/03](docs/03-SRS.md) |
| Algorithm, pseudocode, oracle, UI specification | [docs/04](docs/04-system-design.md) |
| Wire contract, error codes | [docs/05](docs/05-api-specification.md) |
| AWS services, IAM, SAM design, deploy, rollback | [docs/06](docs/06-aws-architecture.md) |
| Task cards, setup commands, workflow | [docs/07](docs/07-implementation-roadmap.md) |
| Test cases TC-001 … TC-080 | [docs/08](docs/08-testing-strategy.md) |
| Risks | [docs/09](docs/09-technical-risks.md) |
| Evidence and assumptions | [docs/10](docs/10-sources-and-assumptions.md) |

## Frozen architecture and stack

- **Infrastructure:** one Python Lambda (`python3.14`, x86_64, 512 MB, 25 s) behind an API Gateway **HTTP API** in `ap-south-1`, deployed with **AWS SAM**. Same origin: `GET /`, `GET /static/{app.js|app.css}`, `POST /analyse`.
- **External services:**
  - **Amazon Location Routes V2** (`geo-routes` `calculate_routes`, IAM/SigV4, no API key), one call per live analysis.
  - **Open-Meteo** `/v1/forecast` with **`models=ecmwf_ifs`**, one batched request. Never `gfs_*`: it is flat at 24,140 m over this region.
- **Runtime dependencies:** **boto3 and botocore only**, pinned with `==` and bundled. Everything else uses the stdlib (`urllib`, `json`, `datetime`, `bisect`, `math`).
- **Frontend:** vanilla HTML, CSS and ES2020 JS with hand-built SVG. No build step and no frameworks.
- **Storage:** none. No database, no application S3, no cache. **Never store, log or commit Amazon Location output** (AWS Service Terms §82).

## Repository conventions

- `src/` is the Lambda `CodeUri`.
  - `src/core/` is **pure**: no I/O, no clock, no environment access, no network.
  - `src/adapters/` holds the only provider code.
  - `src/handler.py` handles HTTP, the deadline and logging.
  - `src/config.py` is the only module that reads the environment.
- `tests/{unit,contract,integration,live}`. `tests/data/` and `src/fixtures/` contain **authored** data only. P1-1 adds one archived Open-Meteo fixture, which must be labelled with its source.
- `tools/` holds dev-only scripts (dev server, probes, capture, latency). Probes print summaries and never write provider responses to disk.
- `docs/evidence/` records **only real, measured results**, with dates and sample sizes.

## Coding standards

- Python 3.14 with type hints everywhere. Use `@dataclass(frozen=True, slots=True)` for models.
- Small, pure functions. Use explicit units in names (`_m`, `_s`, `_km`). Time inside the core is UTC epoch seconds, converted to ISO only at the handler boundary.
- No rounding before ranking. Round only when serializing (3 decimals in the API, 1 in the UI).
- Errors use `AppError` codes from [docs/05 §6](docs/05-api-specification.md). Never put a stack trace, provider message, ARN or coordinates in a response.
- UI rules:
  - Set text with `textContent` and build SVG with `createElementNS`.
  - **Never** use `innerHTML`, `eval`, inline `<script>` or inline `style=` attributes; the CSP forbids them.
  - Show times in IST using `Intl.DateTimeFormat` with `Asia/Kolkata`.
- Load the `dataviz` skill before writing any chart code.
- Lint with `ruff check src tests tools`.

## Testing requirements

- `pytest -q` must be green before every commit. Live tests are opt-in: `pytest -m live`.
- Any change to `src/core` needs its oracle or invariant test first. The `morning_fog_v1` oracle in [docs/04 §5.10](docs/04-system-design.md) must always pass.
- Default tests block the network (autouse fixture in `tests/conftest.py`).
- Keep `src/core` line coverage at or above 90%.
- **Never fabricate** test results, latency figures or benchmark claims.

## Security and data rules

- No credentials in code, the repo, `.env.example` or the browser. Credentials live in `~/.aws` only.
- IAM for the Lambda is limited to `geo-routes:CalculateRoutes` on `arn:aws:geo-routes:<region>::provider/default` plus basic logging.
- Log exactly one `request_summary` JSON line per request. Never log bodies, coordinates, provider payloads, IPs or headers.
- Inputs are bounded: body ≤ 4 KB, allowlisted IDs, integer delay 0–6, start time ≤ 12 h ahead with an explicit offset.
- Keep the live kill switch working (`LiveEnabled=false` returns 503 `LIVE_DISABLED`).

## Scope guardrails

- **Forbidden:**
  - runtime AI (Bedrock, LLMs, agents, RAG, chat, training);
  - auth or user accounts, location tracking, SMS or notifications;
  - navigation or use while driving;
  - IMD scraping, paid datasets;
  - databases, S3 or CloudFront for the app, Maps or Places API keys;
  - microservices, container orchestration, CI/CD beyond local tests.
- Do **not** reopen project selection or implement RaatSahara or FestiveFlow.
- No P2 or P3 work. P1 only after the `p0-freeze` tag, in the order P1-1 → P1-2 → P1-3 → P1-4.
- **Wording:** never "safe" or "unsafe", never accident or risk probabilities. Say "low visibility (model)", not "fog detected". Never present replay as live data or as Amazon Location output. Never switch modes automatically after a failure.
- Never tune thresholds (the 1000 m cutoff, ε, the multipliers) to produce a benefit.

## Development workflow

1. Pick the next unchecked task in [TASKS.md](TASKS.md) and read its card in [docs/07 §9](docs/07-implementation-roadmap.md).
2. Write the tests (TC IDs from [docs/08](docs/08-testing-strategy.md)), implement, then run `ruff check … && pytest -q`.
3. Make small commits in the format `area: change`. **Never backdate commits or rewrite history**; event rules require the repo history to match the event dates.
4. Deploy at milestone gates (`sam build && sam deploy`), run the checks in [docs/06 §4.3](docs/06-aws-architecture.md), and tag `deploy-YYYYMMDD-HHMM`.
5. Update TASKS.md status and the decisions log. Record gate and evidence results in `docs/evidence/`.

## Definition of done

- **Task:** tests and code are done, `ruff` and `pytest -q` are green, docs are updated if behaviour changed, and the work is committed.
- **P0 freeze:**
  - every P0 test case passes;
  - a signed-out cloud URL runs replay, and runs live or shows a truthful coded error;
  - replay is deterministic;
  - provenance, limitations and attribution are visible;
  - IAM, throttles, 7-day logs, the kill switch and the budget are verified.
- **Submission:**
  - the public repo passes the audit;
  - the README has measured results with sample sizes, limitations, costs, attributions and the **AI coding-tool disclosure**;
  - the video is ≤ 3 min, shows AWS, and is reachable signed-out;
  - everything is submitted before Sun 20:00 IST.
