#!/usr/bin/env python3
"""
Simulates a real-world external application (e.g. an e-commerce backend) integrating
with the Distributed Task Scheduler & Worker Engine over HTTP + Webhook Callbacks.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import httpx


SCHEDULER_URL = "http://localhost:8000"
CALLBACK_PORT = 9001
RECEIVED_CALLBACKS: list[dict[str, Any]] = []
CALLBACK_EVENT = threading.Event()


class DemoAppWebhookReceiver(BaseHTTPRequestHandler):
    """Represents the external application's own server receiving callbacks & serving an API."""

    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep terminal output clean

    def do_GET(self) -> None:
        if self.path == "/api/partner-orders":
            body = json.dumps({"orders": [{"id": "ORD-101", "total": 149.50}, {"id": "ORD-102", "total": 89.00}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        payload = json.loads(raw.decode("utf-8")) if raw else {}
        RECEIVED_CALLBACKS.append({"path": self.path, "payload": payload})
        CALLBACK_EVENT.set()
        ack = json.dumps({"received": True}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(ack)))
        self.end_headers()
        self.wfile.write(ack)


async def run_demo() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", CALLBACK_PORT), DemoAppWebhookReceiver)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print(f"[App Server] Listening on port {CALLBACK_PORT} for worker callbacks & HTTP calls...\n")

    try:
        async with httpx.AsyncClient(base_url=SCHEDULER_URL, timeout=15.0, trust_env=False) as client:
            health = (await client.get("/health")).json()
            print(f"1) Connected to Scheduler Engine: {health['status']} (postgres={health['postgres']}, redis={health['redis']})")

            # --- Scenario A: Double-click checkout protection (Idempotency) ---
            print("\n2) Simulating customer double-clicking 'Place Order #ORD-5001'...")
            order_req = {
                "job_type": "pipeline_step",
                "payload": {"step_name": "charge_and_fulfill_ORD_5001"},
                "idempotency_key": "checkout-ORD-5001",
                "priority": 30,
            }
            r1, r2 = await asyncio.gather(
                client.post("/api/v1/jobs", json=order_req),
                client.post("/api/v1/jobs", json=order_req),
            )
            statuses = sorted([r1.status_code, r2.status_code])
            print(f"   HTTP codes returned: {statuses} (202=created, 200=deduplicated)")
            print(f"   Both returned same Job ID: {r1.json()['id'] == r2.json()['id']} ({r1.json()['id']})")

            # --- Scenario B: Generate real CSV invoice & receive webhook callback ---
            print("\n3) Requesting real CSV invoice report + webhook callback when finished...")
            CALLBACK_EVENT.clear()
            report_resp = await client.post(
                "/api/v1/jobs",
                json={
                    "job_type": "generate_report",
                    "payload": {
                        "report_name": "customer_invoice_5001",
                        "format": "csv",
                        "records": [
                            {"sku": "LAPTOP-PRO", "qty": 1, "price_usd": 1499.00},
                            {"sku": "USB-C-HUB", "qty": 2, "price_usd": 49.50},
                        ],
                    },
                    "callback_url": f"http://host.docker.internal:{CALLBACK_PORT}/webhook/invoice-ready",
                    "priority": 25,
                },
            )
            assert report_resp.status_code == 202
            report_job_id = report_resp.json()["id"]

            if CALLBACK_EVENT.wait(timeout=10.0):
                cb = RECEIVED_CALLBACKS[-1]
                print(f"   [Callback Received!] Worker called {cb['path']} -> status={cb['payload']['status']}")
                dl_url = cb["payload"]["result"]["download_url"]
                csv_resp = await client.get(dl_url)
                print(f"   Downloaded generated CSV from {dl_url}:\n")
                for line in csv_resp.text.strip().splitlines():
                    print(f"      {line}")
            else:
                job_info = (await client.get(f"/api/v1/jobs/{report_job_id}")).json()
                print(f"   Callback timed out (host firewall may block container->host); job status={job_info['status']}")

            # --- Scenario C: Worker calls our app's external HTTP API ---
            print("\n4) Submitting real outbound http_request job to fetch partner orders...")
            http_job = (
                await client.post(
                    "/api/v1/jobs",
                    json={
                        "job_type": "http_request",
                        "payload": {
                            "url": f"http://host.docker.internal:{CALLBACK_PORT}/api/partner-orders",
                            "method": "GET",
                        },
                    },
                )
            ).json()
            for _ in range(40):
                check = (await client.get(f"/api/v1/jobs/{http_job['id']}")).json()
                if check["status"] in ("COMPLETED", "DEAD_LETTER"):
                    print(f"   HTTP job {check['status']}! Response JSON: {check['result'].get('json')}")
                    break
                await asyncio.sleep(0.1)

            # --- Scenario D: Multi-stage DAG Workflow ---
            print("\n5) Submitting a 4-node DAG pipeline (extract -> [enrich, score] -> summary_csv)...")
            tag = int(time.time())
            dag_res = (
                await client.post(
                    "/api/v1/dags",
                    json={
                        "nodes": [
                            {"key": "extract", "job_type": "pipeline_step", "payload": {"step_name": "extract_orders"}},
                            {"key": "enrich", "job_type": "pipeline_step", "payload": {"step_name": "enrich_geo"}, "depends_on": ["extract"]},
                            {"key": "score", "job_type": "cpu_heavy_task", "payload": {"iterations": 50000, "rounds": 2}, "depends_on": ["extract"]},
                            {"key": "summary", "job_type": "generate_report", "payload": {"report_name": f"dag_e2e_{tag}", "format": "json"}, "depends_on": ["enrich", "score"]},
                        ]
                    },
                )
            ).json()
            summary_id = dag_res["nodes"]["summary"]["id"]
            for _ in range(60):
                final_job = (await client.get(f"/api/v1/jobs/{summary_id}")).json()
                if final_job["status"] == "COMPLETED":
                    print(f"   DAG Pipeline COMPLETED! Final artifact: {final_job['result']['download_url']}")
                    break
                await asyncio.sleep(0.15)

            print("\nDemo finished! Open http://localhost:3000 to inspect all jobs, DAG stages, and reports.")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    asyncio.run(run_demo())
