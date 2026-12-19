# Repo audit (T-82: TC-074, TC-076)

These are real results. Pass 1 ran before T-81. The card requires pass 2 after T-81 is committed, before the repo is made public.

## Pass 1 (19 Dec 2026, 10:40–10:52 IST, HEAD `4d1d773`, 92 tracked files, 64 commits)

| Check | Method | Result |
| --- | --- | --- |
| Credentials (TC-074), HEAD | `git grep -nIiE` for `AKIA…`, `ASIA…`, `aws_secret`, `aws_session_token`, `PRIVATE KEY`, `x-amz-security-token`, GitHub, Slack and OpenAI token shapes, `password=`, `api_key=` | 3 hits, all expected: 2 doc lines that describe this grep, and the Stubber's dummy `aws_secret_access_key="testing"` in `tests/contract/test_location_adapter.py` |
| Credentials, full history | The same patterns over `git log --all -p` | Only the same dummy key |
| AWS account ID and ARNs | The account ID from STS, any 12-digit number, and `arn:aws…:<12 digits>`, in HEAD and history | 0 hits. The only ARN in the repo is `arn:aws:geo-routes:ap-south-1::provider/default`, which has no account |
| Amazon Location output (TC-074) | `LineString`/`"Legs"` grep, plus a manual read of `tests/data/*` and `src/fixtures/*` | The hits are adapter and probe code, contract tests, and `tests/data/route_two_legs.json`, which is labelled "AUTHORED … Made-up coordinates and totals". No pairs of coordinates with 5 or more decimals anywhere. Both fixtures are authored routes. The archived fixture's weather is labelled Open-Meteo output (allowed by CLAUDE.md for P1-1) |
| Tools never save provider responses | Grep of `tools/` and `src/` for file writes | The only writer is `tools/capture_archived_fixture.py`, which writes the labelled Open-Meteo fixture |
| Personal data in files | Email and IP regexes; owner name, roll number, institute and home-path grep | Emails: only the public `contact@wemakedevs.org` and `info@open-meteo.com`. No IPs other than loopback, no home paths. The LICENSE names the GitHub handle `Manojcs47` |
| Files that must never be committed | History of `RESEARCH.md`, `.env`, `tools/out/`; every path ever tracked, compared with HEAD | Never committed. No file was ever deleted from history. `.aws-sam/`, `.venv/`, `.coverage` and `RESEARCH.md` are ignored. `.env.example` and `samconfig.toml` hold no secrets (profile name and region only) |
| XSS sinks (TC-075 re-check) | `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `eval(`, `new Function`, `document.write` in `src/web`; inline `<script>` and `style=` in `index.html` | 0 hits |
| Pins (TC-076) | Parse `src/requirements.txt` and `requirements-dev.txt`; compare with the installed versions | All 5 use `==` and all match the installed versions: boto3 1.45.5, botocore 1.45.5, pytest 9.2.0, pytest-cov 7.1.0, ruff 0.17.8 |
| Lambda bundle contents | `ls .aws-sam/build/ApiFunction` from the 10:34 build | `src/` modules and assets, boto3 and botocore, and their own dependencies resolved by pip at build time: jmespath 1.1.0, s3transfer 0.19.4, urllib3 2.8.1, python-dateutil 4.0.0, tzdata 2026.6. These are not listed in `src/requirements.txt` |
| Repo visibility | `gh repo view` | `PRIVATE` |

### Findings for the owner

1. **Commit email.**
   - All 64 commits use the institute email as author and committer.
   - Making the repo public will show it.
   - It cannot be changed without rewriting history, which CLAUDE.md forbids. Future commits could use a GitHub noreply address.
2. **Co-Authored-By trailers.**
   - 11 commits from 18–19 Dec (`ce6aaec` … `795944e`) carry the trailer.
   - They stay, because history is not rewritten. Later commits have none.
   - This is consistent with the AI-tool disclosure that T-81 adds to the README.
3. **Summary figures from Amazon Location in the evidence docs.**
   - `gates.md` and `live-smoke.md` record a total route distance (212.7 km), a no-traffic duration (2.71 h) and a vertex count (2260).
   - No geometry, coordinates or per-leg data are committed.
   - docs/06 says "commit nothing". These rounded figures are measurement records that the README's limitations need (for example, that the no-traffic duration is optimistic). The owner decides whether they stay.
   - **Decision (owner, 19 Dec 2026, 11:24 IST): keep them.**
4. **Unpinned dependencies of boto3 in the bundle.** pip resolves them at build time. They are recorded above, and THIRD_PARTY_NOTICES (T-81) should list them.

## Pass 2 (19 Dec 2026, 11:27:50 IST, HEAD `80b6dd4`, after T-81)

| Check | Result |
| --- | --- |
| Credential patterns, HEAD | The 3 expected hits from pass 1, plus this file's own description of the grep |
| Credential patterns, lines added since pass 1 (`4d1d773..HEAD`) | 1 hit: this file's own table row describing the grep |
| TC-074 grep in `README.md`, `THIRD_PARTY_NOTICES.md` and `docs/02` | 0 hits |
| Personal data in `README.md` and `THIRD_PARTY_NOTICES.md` (institute, roll number, home path, personal email) | 0 hits. The README names the GitHub handle and links the public API URL |
| Wording in `README.md` ("safe", "unsafe", "fog detected", accident probability, risk score) | 0 hits |
| Relative links in `README.md` and `THIRD_PARTY_NOTICES.md` | All targets exist |

Result: clean. The repo is still private. Making it public is the owner's action.
