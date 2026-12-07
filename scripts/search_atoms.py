#!/usr/bin/env python3
"""Search the local knowledge-card JSONL index."""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path

INDEX = Path(__file__).resolve().parents[1] / "docs" / "atoms" / "index.jsonl"


def normalized(text: str) -> str:
    return unicodedata.normalize("NFC", " ".join(text.split()).casefold())


def read_atoms():
    with INDEX.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                atom = json.loads(line)
                fields = ("id", "text", "category", "status", "source_path")
                if not isinstance(atom, dict) or any(not isinstance(atom.get(field), str) for field in fields):
                    raise ValueError
                if "active" in atom and not isinstance(atom["active"], bool):
                    raise ValueError
                yield atom
            except ValueError:
                raise ValueError(f"index.jsonl {line_number}번째 줄의 형식이 잘못됐습니다.") from None


def search(args: argparse.Namespace) -> list[dict]:
    query = normalized(" ".join(args.keywords))
    terms = tuple(dict.fromkeys(query.split()))
    category = normalized(args.category or "")
    matches = []
    for atom in read_atoms():
        if not args.include_inactive and not atom.get("active", atom["status"] != "폐기"):
            continue
        atom_id = normalized(atom["id"])
        if category and category not in (normalized(atom["category"]), atom_id.partition("-")[0]):
            continue
        if args.status and atom["status"] != args.status:
            continue

        body = normalized(atom["text"])
        searchable = " ".join((atom_id, body, normalized(atom["source_path"])))
        if not all(term in searchable for term in terms):
            continue
        score = (atom_id == query, query in body, sum(term in body for term in terms))
        matches.append((score, atom))

    matches.sort(key=lambda match: match[0], reverse=True)
    return [atom for _, atom in matches[:args.top_k]]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keywords", nargs="*", help="모두 일치해야 하는 검색어")
    parser.add_argument("--category", help="카테고리 이름 또는 카드 ID 접두사")
    parser.add_argument("--status", help="카드 상태")
    parser.add_argument("--include-inactive", action="store_true", help="폐기된 카드도 검색합니다.")
    parser.add_argument("--top-k", type=int, default=10, help="최대 결과 수 (기본 10)")
    parser.add_argument("--json", action="store_true", help="JSON 배열을 출력합니다.")
    args = parser.parse_intermixed_args()
    if args.top_k < 1:
        parser.error("--top-k는 1 이상이어야 합니다.")

    try:
        matches = search(args)
    except (OSError, UnicodeError):
        print("인덱스를 읽을 수 없습니다. 생성기로 docs/atoms/index.jsonl을 갱신하세요.", file=sys.stderr)
        return 1
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1

    if args.json:
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(matches, ensure_ascii=False))
    elif matches:
        for atom in matches:
            print(f"{atom['id']} [{atom['status']}] {atom['text']}")
            print(f"  {atom['category']} · {atom['source_path']}")
    else:
        print("일치하는 카드가 없습니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
