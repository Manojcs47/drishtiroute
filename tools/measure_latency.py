"""T-80 latency measurement against the deployed stack (TC-067). Dev-only.

For each mode it takes N cold and M warm samples of POST /analyse:
- cold: the function's description is changed first, which makes Lambda start a fresh
  execution environment; the description is cleared again at the end;
- warm: back-to-back requests 1.5 s apart (POST /analyse is throttled to 1 rps).

It records the client-side time from this machine and, from CloudWatch Logs, the server's
`request_summary` (t_total_ms, cold_start) and the Lambda REPORT line (Duration, Init
Duration). Only aggregates are printed; no response body or provider data is kept.

    AWS_PROFILE=drishtiroute-dev .venv/bin/python tools/measure_latency.py \\
        --url https://<api>.execute-api.ap-south-1.amazonaws.com [--cold 3] [--warm 10]
"""

import argparse
import json
import re
import statistics
import time
import urllib.error
import urllib.request

import boto3

FUNCTION = "drishtiroute-api"
LOG_GROUP = "/aws/lambda/drishtiroute-api"
BODIES = {
    "replay": {"mode": "replay", "scenario_id": "morning_fog_v1", "max_delay_hours": 4},
    "live": {"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": 4},
}
REPORT_RE = re.compile(
    r"REPORT RequestId: (\S+)\s+Duration: ([\d.]+) ms.*?(?:Init Duration: ([\d.]+) ms)?\s*$"
)


def post(url: str, body: dict) -> tuple[int, str | None, float]:
    req = urllib.request.Request(
        url.rstrip("/") + "/analyse",
        data=json.dumps(body).encode(),
        headers={"content-type": "application/json"},
        method="POST",
    )
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    ms = (time.perf_counter() - t) * 1000
    try:
        rid = json.loads(raw).get("request_id")
    except ValueError:
        rid = None
    return status, rid, ms


def force_cold(lam, n: int) -> None:
    lam.update_function_configuration(FunctionName=FUNCTION, Description=f"latency cold {n}")
    lam.get_waiter("function_updated_v2").wait(FunctionName=FUNCTION)


def stats(xs: list[float]) -> str:
    if not xs:
        return "n=0"
    return f"n={len(xs)} median={statistics.median(xs):.0f} max={max(xs):.0f} min={min(xs):.0f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--cold", type=int, default=3)
    ap.add_argument("--warm", type=int, default=10)
    ap.add_argument("--modes", nargs="+", default=["replay", "live"])
    args = ap.parse_args()

    lam, logs = boto3.client("lambda"), boto3.client("logs")
    start_ms = int(time.time() * 1000) - 5_000
    samples = []  # (mode, kind, status, request_id, client_ms)
    n = 0
    try:
        for mode in args.modes:
            for _ in range(args.cold):
                n += 1
                force_cold(lam, n)
                samples.append((mode, "cold", *post(args.url, BODIES[mode])))
                time.sleep(1.5)
            for _ in range(args.warm):
                samples.append((mode, "warm", *post(args.url, BODIES[mode])))
                time.sleep(1.5)
    finally:
        lam.update_function_configuration(FunctionName=FUNCTION, Description="")
        lam.get_waiter("function_updated_v2").wait(FunctionName=FUNCTION)

    wanted = {s[3] for s in samples if s[3]}
    summaries, reports = {}, {}
    for _ in range(12):  # logs arrive with a short delay
        time.sleep(5)
        paginator = logs.get_paginator("filter_log_events")
        for page in paginator.paginate(logGroupName=LOG_GROUP, startTime=start_ms):
            for ev in page["events"]:
                msg = ev["message"].strip()
                if msg.startswith('{"type":"request_summary"'):
                    s = json.loads(msg)
                    if s["request_id"] in wanted:
                        summaries[s["request_id"]] = s
                m = REPORT_RE.search(msg)
                if m and m.group(1) in wanted:
                    reports[m.group(1)] = (float(m.group(2)), m.group(3) and float(m.group(3)))
        if wanted <= summaries.keys() and wanted <= reports.keys():
            break

    print(f"statuses: {sorted({(s[0], s[2]) for s in samples})}")
    for mode in args.modes:
        for kind in ("cold", "warm"):
            rows = [s for s in samples if s[0] == mode and s[1] == kind]
            ids = [r[3] for r in rows if r[3]]
            client = [r[4] for r in rows]
            server = [summaries[i]["t_total_ms"] for i in ids if i in summaries]
            dur = [reports[i][0] for i in ids if i in reports]
            init = [reports[i][1] for i in ids if i in reports and reports[i][1]]
            cold_flags = [summaries[i]["cold_start"] for i in ids if i in summaries]
            print(f"\n[{mode} {kind}] client_ms {stats(client)}")
            print(f"  server t_total_ms {stats(server)}")
            print(f"  lambda duration_ms {stats(dur)}")
            print(f"  init_duration_ms {stats(init)}")
            print(f"  cold_start flags: {cold_flags}")
            if mode == "live":
                route = [summaries[i]["t_route_ms"] for i in ids if i in summaries]
                weather = [summaries[i]["t_weather_ms"] for i in ids if i in summaries]
                print(f"  t_route_ms {stats([x for x in route if x is not None])}")
                print(f"  t_weather_ms {stats([x for x in weather if x is not None])}")
                st = [summaries[i]["status"] for i in ids if i in summaries]
                print(f"  statuses: {st}")


if __name__ == "__main__":
    main()
