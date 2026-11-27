"""Bounded actual HTTP liveness, readiness and shutdown smoke (T04)."""
import json
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

BASE = "http://127.0.0.1:8000"


def read(path: str) -> tuple[int, object]:
    with urlopen(BASE + path, timeout=1) as response:
        return response.status, json.load(response)


def main() -> None:
    # Refuse to mistake an existing process for our own server.
    try:
        read("/health/live")
    except URLError:
        pass
    else:
        raise RuntimeError("Port 8000 already serves an HTTP response")

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app",
         "--host", "127.0.0.1", "--port", "8000"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"Server exited early: {proc.returncode}")
            try:
                if read("/health/live") == (200, {"status": "ok"}):
                    break
            except URLError:
                pass
            time.sleep(0.2)
        else:
            raise RuntimeError("Server failed to become live before deadline")
        assert read("/health/ready") == (200, {"status": "ok"})
        status, schema = read("/openapi.json")
        assert status == 200 and isinstance(schema, dict)
        assert "/health/ready" in schema["paths"]
        print("Actual HTTP live, ready and OpenAPI checks PASS")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    try:
        read("/health/live")
    except URLError:
        print("Actual HTTP server unreachable after shutdown: PASS")
    else:
        raise RuntimeError("Unexpected HTTP response after shutdown")


if __name__ == "__main__":
    main()
