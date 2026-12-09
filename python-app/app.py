import os
import time
import math
import socket
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from flask import Flask, jsonify, request
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

app = Flask(__name__)


def count_primes_for_duration(duration_seconds: float) -> int:
    """Prímszámokat keres a megadott másodpercig a CPU terheléséhez."""
    end_time = time.time() + duration_seconds
    count = 0
    num = 2
    while time.time() < end_time:
        is_prime = True
        limit = int(math.isqrt(num))
        for i in range(2, limit + 1):
            if num % i == 0:
                is_prime = False
                break
        if is_prime:
            count += 1
        num += 1
    return count


@app.route("/api/message", methods=["GET"])
def get_message():
    return jsonify({
        "message": "Hello from Python v2.0!",
        "application": "Kubernetes homework"
    })


@app.route("/api/info", methods=["GET"])
def get_info():
    return jsonify({
        "hostname": socket.gethostname(),
        "version": "2.0"
    })


@app.route("/api/compute", methods=["GET"])
def compute():
    raw_seconds = request.args.get("seconds", default="1")
    try:
        seconds = float(raw_seconds)
    except ValueError:
        seconds = 1.0

    # Minimum 0.1 mp, maximum 15 mp engedélyezett
    seconds = max(0.1, min(seconds, 15.0))

    start = time.time()
    result = count_primes_for_duration(seconds)
    elapsed = round(time.time() - start, 2)

    return jsonify({
        "hostname": socket.gethostname(),
        "execution_time": elapsed,
        "calculation": "prime numbers",
        "result": result
    })


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "healthy"}), 200


def send_single_request(backend_url: str, compute_duration: int) -> str:
    url = f"{backend_url.rstrip('/')}/api/compute"
    try:
        resp = requests.get(url, params={"seconds": compute_duration}, timeout=compute_duration + 10)
        resp.raise_for_status()
        data = resp.json()
        return f"OK -> host={data.get('hostname')} time={data.get('execution_time')}s primes={data.get('result')}"
    except Exception as exc:
        return f"ERROR -> {exc}"


def run_load_generator():
    backend_url = os.environ.get("BACKEND_URL", "http://python-backend:5000")
    request_interval = float(os.environ.get("REQUEST_INTERVAL", "1"))
    compute_duration = int(os.environ.get("COMPUTE_DURATION", "5"))
    concurrent_requests = int(os.environ.get("CONCURRENT_REQUESTS", "3"))

    logging.info(
        "Load generator started | BACKEND_URL=%s | INTERVAL=%ss | DURATION=%ss | CONCURRENCY=%s",
        backend_url, request_interval, compute_duration, concurrent_requests
    )

    while True:
        # Futás közbeni ConfigMap / env változások kiolvasása újraindítás esetén
        backend_url = os.environ.get("BACKEND_URL", backend_url)
        request_interval = float(os.environ.get("REQUEST_INTERVAL", request_interval))
        compute_duration = int(os.environ.get("COMPUTE_DURATION", compute_duration))
        concurrent_requests = int(os.environ.get("CONCURRENT_REQUESTS", concurrent_requests))

        logging.info("Sending batch of %d requests...", concurrent_requests)
        with ThreadPoolExecutor(max_workers=concurrent_requests) as executor:
            futures = [
                executor.submit(send_single_request, backend_url, compute_duration)
                for _ in range(concurrent_requests)
            ]
            for future in as_completed(futures):
                logging.info(future.result())

        time.sleep(request_interval)


if __name__ == "__main__":
    mode = os.environ.get("APP_MODE", "server").strip().lower()
    if mode == "load-generator":
        run_load_generator()
    else:
        app.run(host="0.0.0.0", port=5000)
