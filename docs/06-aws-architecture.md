# 06 — AWS architecture

## 1. Principles

- Use the **smallest set of AWS services that does real work**: Lambda for compute, an HTTP API as the public edge, Amazon Location Routes V2 for road routing, and CloudWatch Logs for evidence. No service is added just to raise the count.
- **One region: `ap-south-1` (Mumbai).** It is close to users, and the docs list a Routes V2 endpoint (`routes.geo.ap-south-1.amazonaws.com`). If Gate A shows the account cannot use it, change to another region with a documented Routes endpoint, record the decision in `docs/evidence/gates.md`, and change only the `--region` deploy parameter.
- **Least privilege, no stored data, no VPC** (so no NAT Gateway cost), and cost controls on by default.
- The **SAM managed artifact bucket** is deployment plumbing, not application storage (C8).

```mermaid
flowchart LR
  subgraph acct["AWS account, ap-south-1"]
    api["HTTP API ($default stage)"] --> fn["Lambda drishtiroute-api"]
    fn --> lg["Log group /aws/lambda/drishtiroute-api (7 days)"]
    role["IAM execution role"] -.-> fn
    cfn["CloudFormation stack drishtiroute"] -.-> api
    cfn -.-> fn
    s3["SAM managed artifact bucket"] -.-> cfn
  end
  fn --> loc["Amazon Location Routes V2 endpoint"]
  fn --> om["api.open-meteo.com (internet)"]
  user["Browser"] --> api
```

## 2. Service sheets

### 2.1 AWS Lambda

| Aspect | Specification |
| --- | --- |
| Responsibility | All server compute: routing, validation, static files, both adapters, the optimizer, replay and logging |
| Why | Pay-per-request, no server to run, and enough for about 3 s of work per request |
| Configuration | Name `drishtiroute-api`; runtime `python3.14` (supported, deprecation Jun 2029); handler `handler.lambda_handler`; `CodeUri: src/`; x86_64; 512 MB; timeout 25 s; env `LIVE_ENABLED`, `WEATHER_MODEL=ecmwf_ifs` (the routes region is read from `AWS_REGION`, which Lambda sets to the deploy region, so no `ROUTES_REGION` variable is set); `LoggingConfig: {LogFormat: Text, LogGroup: !Ref ApiLogGroup}`; `ReservedConcurrentExecutions` only when the `ReservedConcurrency` parameter is above 0 |
| Packaging | `sam build` installs `src/requirements.txt` (pinned `boto3` and `botocore`, bundled as AWS recommends). Pure Python, so no container build is needed. Measured at T-31 (19 Dec 2026): 37 MB unzipped, `CodeSize` 18,587,283 bytes (about 18.6 MB zipped). |
| Region | Available in ap-south-1 |
| Permissions | See §2.5 |
| Networking | **No VPC.** Default managed networking gives outbound HTTPS to Amazon Location and Open-Meteo. |
| Integration | Invoked by the HTTP API using AWS_PROXY with payload format 2.0 |
| Cost | The Free Tier allowance is 1M requests and 400,000 GB-s per month (pricing page). Expected use is a few thousand invocations × about 2 s × 0.5 GB, a few thousand GB-s, so effectively within the allowance. |
| Failure scenarios | Cold start with bundled boto3 (measured in T-80). Timeout at 25 s. The reduced concurrency quota on new accounts could throttle bursts, but the gateway throttle (1 rps) sits below it. |
| Local alternative | `tools/dev_server.py` (stdlib), or `sam local start-api` (needs Docker) |
| Cleanup | Removed by `sam delete` |

### 2.2 Amazon API Gateway HTTP API

| Aspect | Specification |
| --- | --- |
| Responsibility | Public HTTPS endpoint, same origin for the UI and API, throttling |
| Why | Cheaper and simpler than a REST API, with native Lambda proxy integration. A Function URL can't set per-route throttles. |
| Configuration | `AWS::Serverless::HttpApi`, `$default` stage with auto-deploy. Routes `GET /`, `GET /static/{file}`, `POST /analyse`. `DefaultRouteSettings: {ThrottlingRateLimit: 5, ThrottlingBurstLimit: 10}`. `RouteSettings: {"POST /analyse": {ThrottlingRateLimit: 1, ThrottlingBurstLimit: 3}}`. No CORS, no authorizer, no access logs (privacy and cost). |
| Region | Available in ap-south-1 |
| Permissions | SAM creates the invoke permission for the Lambda |
| Limits | Integration timeout **30 s (fixed)**; payload 10 MB, but Lambda's synchronous limit is 6 MB. Throttles are "targets rather than guaranteed request ceilings". |
| Cost | About US$1 per million requests (example pricing; check ap-south-1). Expected use is a few thousand requests, so negligible. |
| Failure scenarios | 429 when throttled; 500 or 503 if Lambda fails. The UI handles non-JSON bodies (FR-023). |
| Local alternative | `tools/dev_server.py` emulating payload 2.0 events |
| Cleanup | Removed by `sam delete` |
| Verify at T-31 | **Verified 19 Dec 2026:** SAM accepted `ThrottlingRateLimit` in `RouteSettings`; `get-stages` read back 5/10 default and 1/3 for `POST /analyse`. Original note: SAM accepts `ThrottlingRateLimit` in `RouteSettings`. The SAM docs page shows only `ThrottlingBurstLimit` in its example. Read the values back with `aws apigatewayv2 get-stages --api-id <id>`. If SAM rejects the property, set it after deploy with `aws apigatewayv2 update-stage --route-settings` and record the fallback. |

### 2.3 Amazon Location Service: Routes V2 (`geo-routes`)

| Aspect | Specification |
| --- | --- |
| Responsibility | One real car route per live analysis (geometry, leg distances, durations) |
| Why | The core input: exposure must follow the actual road and its timing, not a straight line. This is a genuine AWS dependency that does real work. |
| Configuration | No resource to create; V2 uses the `provider/default` resource. Calls are made with boto3 `geo-routes.calculate_routes` and IAM SigV4, so **no API key**. Parameters are in [04 §6.1](04-system-design.md). Do **not** request `Tolls`, which moves the call to Premium pricing. |
| Region | Endpoint `routes.geo.ap-south-1.amazonaws.com` (docs). Account access is verified at Gate A. |
| Permissions | `geo-routes:CalculateRoutes` on `arn:aws:geo-routes:${AWS::Region}::provider/default`. The access level is Read, and there are no service-specific condition keys. |
| Quota | 100 CalculateRoutes requests per second per region (docs). We use at most 1 rps because of the gateway throttle. |
| Data rules | Service Terms §82.4 allow no storing or caching, except route results for up to 30 days with HERE or Esri. The provider for ap-south-1 is not documented in what we read. **So we persist nothing, commit nothing and log nothing except counts.** Attribution: link the AWS data-attribution page in the UI. Don't overlay HERE routes on another provider's map; we show no map at all. |
| Cost | Car routing without tolls is the Core tier. The Free Tier gives 10,000 Core routes a month for 3 months (pricing page; account-dependent). The per-1,000 price was not captured in our doc fetch, so check the pricing page before T-05. Expected use is at most 300 calls for the whole event. |
| Failure scenarios | Access denied (account plan or IAM), region not enabled, an SDK too old to have `geo-routes`, throttling, a schema or units surprise. All map to coded errors ([05 §6](05-api-specification.md)). |
| Local alternative | No emulator. Tests use the botocore `Stubber` with authored responses; developers use the real service with their dev profile. |
| Cleanup | Nothing to delete |

### 2.4 Amazon CloudWatch Logs

| Aspect | Specification |
| --- | --- |
| Responsibility | Store the per-request `request_summary` JSON lines and error traces; source of the latency evidence (Logs Insights) |
| Configuration | Explicit `AWS::Logs::LogGroup` named `/aws/lambda/drishtiroute-api` with `RetentionInDays: 7` |
| Permissions | `logs:CreateLogStream` and `logs:PutLogEvents` through the SAM default `AWSLambdaBasicExecutionRole` |
| Cost | Ingestion is cents per GB. Expected volume is a few MB. |
| Privacy | No bodies, coordinates, provider payloads or IPs are logged (FR-027) |
| Cleanup | The log group is deleted with the stack |

### 2.5 AWS IAM

- **Execution role.** SAM generates it. It includes `AWSLambdaBasicExecutionRole` (logs only) plus one inline statement:

  ```json
  {"Effect": "Allow", "Action": "geo-routes:CalculateRoutes",
   "Resource": "arn:aws:geo-routes:ap-south-1::provider/default"}
  ```

  The template builds the ARN with `!Sub "arn:${AWS::Partition}:geo-routes:${AWS::Region}::provider/default"`. There are no other permissions: no S3, no DynamoDB, no `geo-maps` or `geo-places`.
- **Trade-off.** The managed logging policy is broader than a log-group-scoped statement, but it is the AWS standard and limited to CloudWatch Logs. An explicit role would add template complexity for little gain.
- **Developer identity.** Use an IAM Identity Center user (`aws configure sso`) with an admin permission set *for this personal account only*, or an IAM user with access keys kept in `~/.aws/credentials`. Never use root, put MFA on root, and keep **no credentials in the repo or environment files that get committed**.
- **Verification (TC-063).** `aws iam list-role-policies` / `get-role-policy` on the function role should show only the statement above plus the managed basic execution policy.

### 2.6 AWS CloudFormation and SAM (including the managed artifact bucket)

| Aspect | Specification |
| --- | --- |
| Responsibility | Declarative deployment of the stack `drishtiroute`; rollback on failed deploys |
| Tooling | SAM CLI, installed with `pipx install aws-sam-cli`. AWS recommends its native installer; pip into an isolated environment is the documented alternative, and pipx does exactly that. |
| Artifact bucket | `sam deploy --resolve-s3` creates and reuses `aws-sam-cli-managed-default-*`. It holds only deployment zips. |
| Cost | CloudFormation is free for AWS resource types. S3 costs cents. |
| Cleanup | `sam delete` removes the stack and offers to empty the artifacts |

### 2.7 AWS Budgets (manual, console)

- Create a monthly cost budget of **US$5** with email alerts at 50% and 80% (actual) and 100% (actual and forecast).
- Budgets alert; they do **not** stop spending. Throttles, the kill switch and teardown are the real controls.

### 2.8 Services deliberately not used

| Service | Why not |
| --- | --- |
| DynamoDB, RDS, application S3, CloudFront | Nothing to persist or cache (D-05) |
| Bedrock, SageMaker | No runtime AI; the problem is deterministic |
| Amplify, Cognito | No accounts. Lambda serves the static UI. |
| EventBridge, Step Functions, SNS | No schedules, workflows or notifications |
| VPC, NAT Gateway | Not needed for public egress. NAT would cost about US$1/day. |
| WAF | Its base monthly fee exceeds the cost target. Gateway throttles are enough for a demo. |
| Amazon Location Maps and Places | No basemap or geocoding in scope (P2). Avoids API key handling. |

## 3. SAM template design (implemented in T-31; described here, not written)

| Element | Type | Key properties |
| --- | --- | --- |
| Parameter `LiveEnabled` | String | `AllowedValues: ["true", "false"]`, default `"true"` → env `LIVE_ENABLED` |
| Parameter `ReservedConcurrency` | Number | Default `0`, min 0, max 5 |
| Condition `UseReservedConcurrency` | — | `!Not [!Equals [!Ref ReservedConcurrency, 0]]` |
| `ApiLogGroup` | `AWS::Logs::LogGroup` | `LogGroupName: /aws/lambda/drishtiroute-api`, `RetentionInDays: 7` |
| `HttpApi` | `AWS::Serverless::HttpApi` | Throttling as in §2.2. No `CorsConfiguration`. |
| `ApiFunction` | `AWS::Serverless::Function` | As in §2.1. `ReservedConcurrentExecutions: !If [UseReservedConcurrency, !Ref ReservedConcurrency, !Ref AWS::NoValue]`. `Events`: three `HttpApi` events with `ApiId: !Ref HttpApi`. `Policies`: the inline statement from §2.5. |
| Output `ApiUrl` | — | `!Sub "https://${HttpApi}.execute-api.${AWS::Region}.${AWS::URLSuffix}/"` |
| Output `FunctionName` | — | `!Ref ApiFunction` |

`samconfig.toml` (committed, no secrets) sets:

- stack `drishtiroute`, region `ap-south-1`;
- `resolve_s3 = true`, `capabilities = "CAPABILITY_IAM"`, `confirm_changeset = true`;
- `parameter_overrides = "LiveEnabled=true ReservedConcurrency=0"`.

**Reserved concurrency (C3).** Lambda allows reserving only up to "unreserved account concurrency minus 100", and new accounts have reduced quotas. At Gate C, run `aws lambda get-account-settings`. Set `ReservedConcurrency=2` only if `UnreservedConcurrentExecutions` is at least 102; otherwise leave it at 0.

## 4. Procedures

### 4.1 First-time account setup (owner, T-00 and T-02)

1. The owner builds on the **Free account plan** (decision of 19 Dec 2026).
   - AWS's Free Tier supported-services list for "Sign up for AWS (new)" includes Amazon Location Service, Lambda, API Gateway, CloudFormation, CloudWatch Logs, Budgets and IAM (checked 19 Dec 2026). It doesn't say which Location APIs are covered, so Gate A remains the real test.
   - Free plans can't redeem other promotional credits. The plan ends after 6 months or when its credits run out, whichever comes first.
   - Amazon Location includes 10,000 Routes (Core) requests a month for 3 months. This project's total call volume is far below that.
   - If Gate A is denied for plan reasons, stop and ask the owner before upgrading. Upgrading is the owner's decision, and remaining credits carry over.
2. Enable MFA on root. Create the developer identity (§2.5). Run `aws configure sso --profile drishtiroute-dev` or `aws configure --profile drishtiroute-dev`.
3. Create the US$5 budget (§2.7).
4. Check: `aws sts get-caller-identity --profile drishtiroute-dev` should not return the root ARN.

### 4.2 Deploy

```bash
export AWS_PROFILE=drishtiroute-dev AWS_REGION=ap-south-1
sam validate --lint
sam build                  # uses local python3.14; no container needed (pure Python)
sam deploy --guided        # first time only; saves samconfig.toml
sam deploy                 # subsequent deploys
```

### 4.3 Post-deploy verification (TC-061 to TC-065, TC-079)

```bash
URL=$(aws cloudformation describe-stacks --stack-name drishtiroute \
      --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text)
curl -sSI "$URL"                                  # 200, text/html, CSP header
curl -sS -X POST "$URL/analyse" -H 'content-type: application/json' \
     -d '{"mode":"replay","scenario_id":"morning_fog_v1","max_delay_hours":4}' | python3 -m json.tool
aws apigatewayv2 get-stages --api-id <api-id>      # read back throttle settings
aws lambda get-function-configuration --function-name drishtiroute-api
aws logs tail /aws/lambda/drishtiroute-api --since 10m
```

Then open `$URL` in a **signed-out / private** browser window at desktop and 360 px widths.

### 4.4 Rollback

- **A failed deploy** rolls back automatically in CloudFormation.
- **A deploy that succeeds but is bad:**

  ```bash
  git checkout <last-good-tag>
  sam build && sam deploy
  git checkout -
  ```

  Tag every verified deploy as `deploy-YYYYMMDD-HHMM`.
- **Kill switch:** `sam deploy --parameter-overrides LiveEnabled=false ReservedConcurrency=0`. Live then returns 503 `LIVE_DISABLED`; replay keeps working.

### 4.5 Teardown (after judging, owner's decision)

```bash
sam delete --stack-name drishtiroute --region ap-south-1
```

Then confirm that the log group and the API are gone, and delete the budget if it is no longer wanted.

## 5. Cost model (estimate, not a quote)

| Item | Expected event usage | Expected cost |
| --- | --- | --- |
| Amazon Location Routes (Core) | ≤ 300 calls | Within the free tier if the account qualifies; otherwise a small amount (check the per-1,000 price) |
| Lambda | A few thousand invocations, ≤ about 5,000 GB-s | Within the free allowance |
| HTTP API | A few thousand requests | < US$0.01 |
| CloudWatch Logs | < 50 MB | < US$0.05 |
| S3 artifacts | < 200 MB stored | < US$0.01 |
| **Target** | | **≤ US$5 total, excluding tax**, with a US$5 budget alert |

The main risk is public abuse of the endpoint. Mitigations: per-route throttles, the kill switch, `sam delete` after judging, and the budget alert. Open-Meteo is free but non-commercial, with no availability guarantee ([09](09-technical-risks.md) R-03, R-09).

## 6. Gate checklist (record results in `docs/evidence/gates.md` during T-03 to T-05)

| Gate | Check | Pass condition |
| --- | --- | --- |
| A | `aws sts get-caller-identity` | Non-root identity |
| A | `boto3.client("geo-routes", region_name="ap-south-1").calculate_routes(...)` via `tools/probe_route.py` | Success. 1 route; legs are `Vehicle`/`Car`; `LineString` populated; totals plausible (about 200–260 km, 2–5 h), which confirms metres and seconds. The time range was 3–5 h until Gate A (19 Dec 2026): the route is requested without traffic, so a free-flow time below 3 h is expected. `PricingBucket` is recorded. |
| B | `tools/probe_weather.py` on the real route's bin midpoints | List of N, units `m`, full hourly coverage of the window; min, max and distinct values recorded |
| C | Hello deploy plus `aws lambda get-account-settings` | Signed-out URL works. Inside Lambda: `boto3.__version__` printed, `"geo-routes" in boto3.session.Session().get_available_services()`, Open-Meteo reachable. Concurrency settings recorded. |
