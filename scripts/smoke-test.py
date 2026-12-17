"""Post-deployment HTTP smoke test for FreshMart."""

import sys
import time
import urllib.request


def wait_for_ready(url: str, retries: int = 20, delay_seconds: int = 2) -> None:
    """Poll readiness endpoint until HTTP 200 or fail after retries."""
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:  # nosec B310
                if resp.status == 200:
                    print(f"Smoke test passed on attempt {attempt}: {url}")
                    return
        except Exception as exc:
            last_error = exc
        time.sleep(delay_seconds)
    raise SystemExit(f"Smoke test failed for {url}: {last_error}")


if __name__ == "__main__":
    target_url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8088/ready"
    wait_for_ready(target_url)
