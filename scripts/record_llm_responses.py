"""Record REAL parser-LLM answers for the language evaluation set (replaces the synthetic ones).

    python scripts/record_llm_responses.py            (needs LLM_PROVIDER, LLM_MODEL / LLM_API_KEY in .env)
    python scripts/record_llm_responses.py --limit 20 --out tests/fixtures/llm_recorded/parse_responses.json

Sends every query of tests/fixtures/language_eval.json through the same prompt, schema and client the
Conversation agent uses (app/agents/conversation/parser.py), with a generous timeout, and writes the answers
with "source": "<provider>:<model>". CI then replays them, so tests/unit/test_conversation_eval.py measures
the
real model. A query the model failed on is stored as null (counted as a failure by the eval).
This calls a paid API once per query: check the count first (--limit).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agents.conversation import parser  # noqa: E402
from app.clients.llm_client import get_llm_client  # noqa: E402

EVAL = ROOT / "tests" / "fixtures" / "language_eval.json"
OUT = ROOT / "tests" / "fixtures" / "llm_recorded" / "parse_responses.json"
TIMEOUT_MS = 20000


async def record(limit: int | None, out: Path) -> int:
    llm = get_llm_client()
    if not llm.enabled:
        print("LLM is not configured (LLM_PROVIDER / LLM_MODEL / LLM_API_KEY)", file=sys.stderr)
        return 1
    data = json.loads(EVAL.read_text(encoding="utf-8"))
    items = data["items"][:limit] if limit else data["items"]
    responses: dict[str, object] = {}
    for n, it in enumerate(items, start=1):
        answer = await llm.json_call(
            parser.system_prompt(),
            parser.user_message(it["text"], it["language"], datetime.fromisoformat(data["meta"]["now"])),
            parser.EXTRACTION_SCHEMA,
            timeout_ms=TIMEOUT_MS,
            name="travel_request",
        )
        responses[it["id"]] = {"source": f"{llm.provider}:{llm.model}", "response": answer}
        print(f"{n}/{len(items)} {it['id']}: {'ok' if answer else 'FAILED ' + str(llm.last.error)}")
    meta = {"source": f"{llm.provider}:{llm.model}", "note": "Recorded with scripts/record_llm_responses.py"}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"meta": meta, "responses": responses}, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    return asyncio.run(record(args.limit, args.out))


if __name__ == "__main__":
    sys.exit(main())
