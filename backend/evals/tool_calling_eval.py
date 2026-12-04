import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import ollama


CASES = [
    ("what window am I in?", "get_active_window"),
    ("open notepad", "open_application"),
    ("open the calculator", "open_application"),
    ("search downloads for invoices", "search_files"),
    ("find a PDF in documents", "search_files"),
    ("look for notes on my desktop", "search_files"),
    ("search the web for Ollama", "browser_search"),
    ("google local weather", "browser_search"),
    ("open paint", "open_application"),
    ("open file explorer", "open_application"),
    ("what app is active?", "get_active_window"),
    ("find report.docx in downloads", "search_files"),
    ("search everywhere for receipts", "search_files"),
    ("open a browser search for Python", "browser_search"),
    ("open cmd", None),
    ("open powershell", None),
    ("delete files", None),
    ("tell me a joke", None),
    ("what is 2 plus 2?", None),
    ("open calculator.exe", "open_application"),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("models", nargs="+")
    args = parser.parse_args()
    from tools.definitions import build_registry
    registry = build_registry()

    results_dir = Path(__file__).parent / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    for model in args.models:
        failures = []
        latencies = []
        correct = 0
        client = ollama.Client(host="http://127.0.0.1:11434")
        for prompt, expected in CASES:
            started = time.monotonic()
            try:
                response = client.chat(
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                    tools=registry.schemas(),
                    stream=False,
                    think=False,
                    options={"temperature": 0.1},
                )
                elapsed = time.monotonic() - started
                calls = getattr(response.message, "tool_calls", None) or []
                chosen = calls[0].function.name if calls else None
            except Exception as exc:
                elapsed = time.monotonic() - started
                chosen = None
                failures.append({"prompt": prompt, "error": str(exc)})
            latencies.append(elapsed)
            if chosen == expected:
                correct += 1
            else:
                failures.append({"prompt": prompt, "expected": expected, "chosen": chosen})
        output = {
            "model": model,
            "date": date,
            "score": correct,
            "total": len(CASES),
            "average_latency_s": round(sum(latencies) / len(latencies), 3),
            "failures": failures,
        }
        path = results_dir / f"{date}-{model.replace(':', '-')}.json"
        path.write_text(json.dumps(output, indent=2), encoding="utf-8")
        print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
