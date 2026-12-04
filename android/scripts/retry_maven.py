"""Bounded backoff for explicit Maven HTTP 429 resolution failures only."""
import argparse
import subprocess
import sys
import time


def run_with_rate_limit_retries(command, delays=(120, 300)):
    for attempt in range(len(delays) + 1):
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        output = result.stdout or ""
        print(output, end="", flush=True)
        if result.returncode == 0:
            return 0
        rate_limited = ("Received status code 429 from server: Too Many Requests" in output
                        and "Could not resolve" in output)
        if not rate_limited or attempt == len(delays):
            return result.returncode
        delay = delays[attempt]
        print(f"Maven HTTP 429: keeping cached downloads; waiting {delay}s before attempt {attempt + 2}.", flush=True)
        time.sleep(delay)
    raise AssertionError("Unreachable retry state")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    command = parser.parse_args().command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("A build command is required")
    return run_with_rate_limit_retries(command)


if __name__ == "__main__":
    sys.exit(main())
