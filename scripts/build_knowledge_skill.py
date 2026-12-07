#!/usr/bin/env python3
"""Build the conversation-vectorization skill and JSONL index from UTF-8 cards."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path, PurePosixPath, PureWindowsPath

ROOT = Path(__file__).resolve().parent.parent
ATOMS_DIR = ROOT / "docs" / "atoms"
SKILL_OUT = ROOT / "skills" / "conversation-vectorization" / "SKILL.md"
JSONL_OUT = ATOMS_DIR / "index.jsonl"

HEADER = re.compile(r"^\[([^|\]]+)\|([^|\]]+)\|([^|\]]+)\]\s*(.*)$")
CATEGORIES = {
    "ACT": "후속 작업",
    "ARCH": "아키텍처",
    "DEC": "결정사항",
    "SEC": "보안 · 개인정보",
}


def parse_atom(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if not 1 <= len(lines) <= 3 or any(not line.strip() for line in lines):
        raise ValueError("내용이 있는 1~3줄이 필요합니다.")

    match = HEADER.fullmatch(lines[0])
    if not match:
        raise ValueError("첫 줄은 [ID | 상태 | 원본경로]로 시작해야 합니다.")

    atom_id, status, source_path, first_summary = (part.strip() for part in match.groups())
    if not all((atom_id, status, source_path)):
        raise ValueError("ID, 상태, 원본경로를 모두 입력하세요.")
    source = PurePosixPath(source_path)
    if not source.parts or source.is_absolute() or ".." in source.parts or PureWindowsPath(source_path).drive or "\\" in source_path:
        raise ValueError("원본경로는 저장소 기준 상대경로여야 합니다.")

    body = ([first_summary] if first_summary else []) + [line.strip() for line in lines[1:]]
    if not body:
        raise ValueError("요약 내용을 입력하세요.")

    prefix = atom_id.split("-", 1)[0].upper()
    return {
        "id": atom_id,
        "status": status,
        "source_path": source_path,
        "category": CATEGORIES.get(prefix, "기타 결정사항"),
        "atom_file": path.relative_to(ROOT).as_posix(),
        "lines": body,
        "text": " ".join(body),
    }


def build(strict: bool) -> int:
    atoms = {}
    invalid = False
    for path in sorted(ATOMS_DIR.glob("*.txt")):
        try:
            atom = parse_atom(path)
            if atom["id"] in atoms:
                raise ValueError(f"중복 ID {atom['id']}")
            atoms[atom["id"]] = atom
        except (OSError, ValueError) as error:
            invalid = True
            print(f"[경고] {path.name}: {error}", file=sys.stderr)

    if strict and invalid:
        return 1
    if not atoms:
        print("오류: docs/atoms/에 유효한 카드가 없습니다.", file=sys.stderr)
        return 1

    grouped = defaultdict(list)
    for atom in sorted(atoms.values(), key=lambda item: item["id"]):
        grouped[atom["category"]].append(atom)

    markdown = [
        "---",
        "name: conversation-vectorization",
        'description: "사용자가 제공한 대화에서 결정과 후속 작업을 압축 카드로 추출하고, 검색과 벡터 DB 입력에 사용할 JSONL을 생성한다."',
        "---",
        "",
        "# 대화 벡터화",
        "",
        "이 파일은 `scripts/build_knowledge_skill.py`로 생성합니다.",
        "",
        "## 대화에서 카드 만들기",
        "",
        "1. 사용자가 제공하고 재사용을 허용한 대화에서 결정, 제안, 미해결 항목, 후속 작업을 구분하세요.",
        "2. 항목 하나를 카드 하나로 만들고 고유 ID를 붙이세요. 첫 줄을 `[ID | 상태 | 원본경로]`로 시작하고, 원문 의미를 유지하면서 1~3줄로 요약하세요.",
        "3. 원본 경로는 저장소 기준 상대 경로를 쓰세요. 카드에는 원문 재사용에 필요한 요점만 남기고 인증정보와 개인 식별정보는 제외하세요.",
        "4. `docs/atoms/`에 UTF-8 텍스트로 저장하고 저장소 루트에서 `python scripts/build_knowledge_skill.py --strict`를 실행하세요.",
        "",
        "## 생성된 카드 인덱스",
        "",
        "상세 근거는 각 카드의 원본에서 확인하세요. `docs/atoms/index.jsonl`의 `text`가 이후 임베딩에 사용할 입력입니다.",
        "",
    ]
    for category, entries in sorted(grouped.items()):
        markdown.append(f"## {category}")
        markdown.append("")
        for atom in entries:
            source = atom["source_path"]
            missing = "" if (ROOT / source).is_file() else " · 원본 문서 없음"
            markdown.append(f"- **`{atom['id']}`** ({atom['status']}) · 원본 `{source}`{missing}")
            markdown.extend(f"  - {line}" for line in atom["lines"])
        markdown.append("")

    SKILL_OUT.parent.mkdir(parents=True, exist_ok=True)
    SKILL_OUT.write_bytes("\n".join(markdown).encode("utf-8"))
    index = "".join(json.dumps(atom, ensure_ascii=False) + "\n" for atom in atoms.values())
    JSONL_OUT.write_bytes(index.encode("utf-8"))
    print(f"완료: {len(atoms)}개 카드 → {SKILL_OUT.relative_to(ROOT)}, {JSONL_OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="잘못된 카드가 있으면 생성물을 유지하고 실패합니다.")
    raise SystemExit(build(strict=parser.parse_args().strict))
