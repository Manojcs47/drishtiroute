# Gate and toolchain evidence

Only real, measured results are recorded here, with dates.

## T-02 toolchain (19 Dec 2026, IST morning, x86_64 Linux dev machine)

| Tool | Version | How installed |
| --- | --- | --- |
| Python | 3.14.4 | system |
| uv | 0.11.21 | pre-installed |
| AWS CLI | 2.44.5 | official user-local installer (`~/.local/aws-cli`) |
| SAM CLI | 1.175.0 | `pipx install aws-sam-cli` |
| boto3 / botocore | 1.45.5 / 1.45.5 | pinned with `==` in `src/requirements.txt` |
| pytest / pytest-cov / ruff | 9.2.0 / 7.1.0 / 0.17.8 | pinned in `requirements-dev.txt` |

`'geo-routes' in boto3.session.Session().get_available_services()` printed `True` with boto3 1.45.5.

## Gate A (route), Gate B (weather), Gate C (cloud)

Not run yet: these wait on the owner's AWS account and the `drishtiroute-dev` profile (T-00).
