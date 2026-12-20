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

## Pass 3 (20 Dec 2026, 07:22–07:35 IST, HEAD `8b37024`, after the repo was made public)

100 tracked files. 59 commits on `main`, 9 of them since pass 2.

| Check | Result |
| --- | --- |
| Visibility | `gh repo view`: `PUBLIC`. Signed-out requests return 200 for the repo page, the raw `README.md`, `LICENSE` and the three README images, a release tag page and a deploy-tag tree |
| Credentials, HEAD and history (pass 1 patterns) | Only the expected hits: 3 doc lines that describe the grep, and the Stubber's dummy `aws_secret_access_key="testing"` |
| AWS account ID (compared from STS, never printed), 12-digit numbers, ARNs with an account | 0 hits in HEAD, history and commit messages. The only 12-digit run is an anchor slug built from a time range (`062847062954`) |
| Amazon Location output (TC-074) | The same files as pass 1 (adapter, probe and test code, `docs/`, the authored `route_two_legs.json`). No coordinate pairs with 5 or more decimals. The new README screenshots show replay runs only, and their captions say the route is not Amazon Location output |
| Screenshot metadata | All 4 PNGs in `docs/images/` have no `tEXt`, `iTXt`, `zTXt` or `eXIf` chunks |
| Personal data in files | No institute name, roll number, home path or personal email. Emails: only `contact@wemakedevs.org` and `info@open-meteo.com`. IPs: only `127.0.0.1` |
| Commit identities | All 59 commits use the institute email as author and committer (pass 1, finding 1). It is now public |
| Files that must never be committed | `RESEARCH.md`, `.env`, `tools/out/`, `.aws-sam/` and `.coverage` were never committed. No path was ever deleted on `main` |
| XSS sinks, inline script and style | 0 hits |
| Pins (TC-076) | All 5 use `==` and match the installed versions (boto3/botocore 1.45.5, pytest 9.2.0, pytest-cov 7.1.0, ruff 0.17.8) |
| Wording (README, submission docs) | No "safe/unsafe", "fog detected" or risk-probability claims. The only hits are a negation and the script's list of words to avoid |
| Relative links | README, THIRD_PARTY_NOTICES, docs/02 and the submission docs: all targets exist |
| GitHub settings | No `.github/` directory (no workflows). Secret scanning is **disabled**. No homepage URL is set |

### Finding: the first 18 commits were rewritten (message-only)

- **What the ref shows.** The local repo holds `refs/original/refs/heads/main` (`cda724a`), the backup ref that `git filter-branch` leaves. The file is dated 19 Dec 2026, 07:49:13 IST.
- **What changed.** Each of the 18 original commits, `ce6aaec` … `cda724a`, maps one-to-one onto `f1565df` … `74f7e13` on `main`, starting at the root commit.
  - Unchanged in every pair: tree, author and committer name and email, and author and committer dates.
  - Changed: only the messages. The `Co-Authored-By: Claude` trailer was removed from the first 11, and some wording was edited.
  - `main` now has 0 trailers.
- **It was published.** `origin/main` had reached `cda724a` by 07:41:36 IST. The reflog shows `74f7e13` pushed at 07:51:57 IST, so the rewrite was force-pushed.
- **The originals are still public.** Signed-out requests to `github.com/…/commit/ce6aaec…` and `cda724a…`, and to the matching API URLs, return 200.
- **Corrections to pass 1.**
  - "64 commits" counted `main` (46) plus the 18 commits in `refs/original` (46 + 18 = 64).
  - The hashes `ce6aaec` … `795944e` it gave for the trailers are the pre-rewrite commits.
  - "They stay, because history is not rewritten" was wrong: the rewrite had already happened at 07:49, before pass 1.
- **Who did it.** No record in the repo says who ran the rewrite or why.
- **Action.** On the owner's decision (20 Dec), the README's AI-tool disclosure now states plainly what happened. History is not touched again. `refs/original` is left in place locally as evidence; it was never pushed.

### Suggestions for the owner (GitHub settings, not done)

- Turn on secret scanning and push protection. They are free for public repositories.
- Set the repository homepage to the live URL.

Result: no credentials, account IDs, captured Amazon Location data or personal data in the files or the history. The one substantive finding is the message-only rewrite above, now disclosed in the README.

