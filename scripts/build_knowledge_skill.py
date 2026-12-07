#!/usr/bin/env python3
"""Build the conversation-vectorization skill and JSONL index from UTF-8 cards."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import defaultdict
from hashlib import sha256
from pathlib import Path, PurePosixPath, PureWindowsPath

ROOT = Path(__file__).resolve().parent.parent
ATOMS_DIR = ROOT / "docs" / "atoms"
SKILL_OUT = ROOT / "skills" / "conversation-vectorization" / "SKILL.md"
JSONL_OUT = ATOMS_DIR / "index.jsonl"

HEADER = re.compile(r"^\[([^|\]]+)\|([^|\]]+)\|([^|\]]+)\]\s*(.*)$")
STATUSES = ("확정", "제안", "미결정", "예정", "진행", "검증", "차단", "폐기")
SENSITIVE = re.compile(
    r"(?<![a-z0-9])(?:gh[pousr]_[a-z0-9]{4,}|github_pat_[a-z0-9_]{8,}|"
    r"AIza[a-z0-9_-]{8,})"
    r"|(?<![a-z0-9-])sk-(?:(?:proj|svcacct|admin)-[a-z0-9_-]{20,}|[a-z0-9]{20,})(?![a-z0-9_-])"
    r"|(?<![a-z0-9])Authorization[ \t]*:[ \t]*Bearer[ \t]+[a-z0-9._~+/=-]{8,}"
    r"|(?<![a-z0-9])Bearer[ \t]+(?:[a-z0-9]{24,}|"
    r"(?=[a-z0-9._~+/=-]*[0-9])[a-z0-9._~+/=-]{8,}|eyJ[a-z0-9_-]+\.[a-z0-9_-]+\.[a-z0-9_-]+)"
    r"|[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}\b",
    re.IGNORECASE | re.ASCII,
)
CARD_LIMIT = 50
BLOCKED_LIMIT = 5
RECENT_PER_CATEGORY = 2
CATEGORIES = {
    "ACT": "후속 작업",
    "ARCH": "아키텍처",
    "DEC": "결정사항",
    "SEC": "보안 · 개인정보",
}


def natural_id(atom_id: str) -> tuple:
    parts = re.split(r"([0-9]+)", atom_id.casefold())
    for index in range(1, len(parts), 2):
        digits = parts[index].lstrip("0")
        parts[index] = (len(digits), digits)
    return tuple(parts), atom_id


def parse_atom(path: Path, strict: bool) -> dict:
    if not path.resolve().is_relative_to(ATOMS_DIR):
        raise ValueError("카드 파일이 docs/atoms/ 외부를 참조합니다.")
    content = path.read_text(encoding="utf-8-sig")
    if strict and (SENSITIVE.search(path.name) or SENSITIVE.search(content)):
        raise ValueError("민감정보 패턴이 감지됐습니다.")
    lines = content.splitlines()
    if not 1 <= len(lines) <= 3 or any(not line.strip() for line in lines):
        raise ValueError("내용이 있는 1~3줄이 필요합니다.")

    match = HEADER.fullmatch(lines[0])
    if not match:
        raise ValueError("첫 줄은 [ID | 상태 | 원본경로]로 시작해야 합니다.")

    atom_id, status, source_path, first_summary = (part.strip() for part in match.groups())
    if not atom_id or not source_path:
        raise ValueError("ID와 원본경로를 입력하세요.")
    if status not in STATUSES:
        raise ValueError("허용되지 않은 상태입니다.")
    source = PurePosixPath(source_path)
    if (
        not source.parts or source.is_absolute() or ".." in source.parts
        or PureWindowsPath(source_path).drive or "\\" in source_path
    ):
        raise ValueError("원본경로는 저장소 기준 상대경로여야 합니다.")

    body = ([first_summary] if first_summary else []) + [line.strip() for line in lines[1:]]
    if not body:
        raise ValueError("요약 내용을 입력하세요.")

    prefix = atom_id.split("-", 1)[0].upper()
    normalized = unicodedata.normalize("NFC", " ".join(" ".join(body).split()))
    return {
        "id": atom_id,
        "status": status,
        "source_path": source_path,
        "category": CATEGORIES.get(prefix, "기타 결정사항"),
        "atom_file": path.relative_to(ROOT).as_posix(),
        "lines": body,
        "text": normalized,
        "content_hash": sha256(normalized.encode("utf-8")).hexdigest()[:16],
        "active": status != "폐기",
        "char_count": len(normalized),
    }


def render_cards(markdown: list[str], cards: list[dict], source_available: dict[str, bool]) -> None:
    for card in cards:
        source = card["source_path"]
        missing = "" if source_available[source] else " · 원본 문서 없음"
        markdown.append(f"- **`{card['id']}`** ({card['status']}) · 원본 `{source}`{missing}")
        markdown.extend(f"  - {line}" for line in card["lines"])
    markdown.append("")


def build(strict: bool, require_sources: bool) -> int:
    atoms = {}
    source_available = {}
    invalid = False
    for path in sorted(ATOMS_DIR.glob("*.txt")):
        name = "<카드명 마스킹>" if strict and SENSITIVE.search(path.name) else path.name
        try:
            atom = parse_atom(path, strict)
            if atom["id"] in atoms:
                raise ValueError(f"중복 ID {atom['id']}")
            source_path = atom["source_path"]
            if source_path not in source_available:
                source = (ROOT / source_path).resolve()
                source_available[source_path] = source.is_relative_to(ROOT) and source.is_file()
            if require_sources and not source_available[source_path]:
                print(f"[경고] {name}: 원본 문서 없음", file=sys.stderr)
            atoms[atom["id"]] = atom
        except (OSError, UnicodeError):
            invalid = True
            print(f"[경고] {name}: UTF-8 카드 또는 원본 경로를 읽을 수 없습니다.", file=sys.stderr)
        except ValueError as error:
            invalid = True
            print(f"[경고] {name}: {error}", file=sys.stderr)

    if (strict and invalid) or (require_sources and False in source_available.values()):
        return 1
    if not atoms:
        print("오류: docs/atoms/에 유효한 카드가 없습니다.", file=sys.stderr)
        return 1

    ordered = sorted(atoms.values(), key=lambda item: natural_id(item["id"]))
    grouped = defaultdict(list)
    for atom in ordered:
        if atom["active"]:
            grouped[atom["category"]].append(atom)
    compact = len(ordered) > CARD_LIMIT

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
        "5. 카드 하나만 읽어도 주어·대상·결정·제약을 알 수 있게 쓰세요. ‘이것’, ‘위 내용’, ‘해당 항목’ 같은 지시어는 쓰지 마세요.",
        f"6. 상태는 {', '.join(f'`{status}`' for status in STATUSES)} 중 하나를 사용하세요.",
        "",
        "## 생성된 카드 인덱스",
        "",
        "상세 근거는 각 카드의 원본에서 확인하세요. `docs/atoms/index.jsonl`의 `text`가 이후 임베딩에 사용할 입력입니다.",
        "카드 전체에서 찾으려면 `python scripts/search_atoms.py 키워드`를 실행하세요.",
        "",
    ]
    inactive_count = len(ordered) - sum(len(entries) for entries in grouped.values())
    if inactive_count:
        markdown.extend([f"폐기 카드 {inactive_count}개는 JSONL에 보관됩니다.", ""])
    pinned_ids = set()
    if compact:
        markdown.extend([
            "카테고리별 활성 건수, 가장 낮은 번호의 확정 카드, 가장 높은 번호의 활성 카드 최대 2개를 표시합니다.",
            "",
        ])
        blocked = [atom for atom in ordered if atom["active"] and atom["status"] == "차단"][:BLOCKED_LIMIT]
        if blocked:
            markdown.extend(["## 우선 확인할 차단 카드", ""])
            render_cards(markdown, blocked, source_available)
            pinned_ids = {atom["id"] for atom in blocked}
    for category, entries in sorted(grouped.items()):
        markdown.append(f"## {category}" + (f" (활성 {len(entries)}개)" if compact else ""))
        markdown.append("")
        visible = entries
        if compact:
            baseline = next((atom for atom in entries if atom["status"] == "확정"), None)
            excluded_ids = pinned_ids | ({baseline["id"]} if baseline else set())
            remaining = [atom for atom in reversed(entries) if atom["id"] not in excluded_ids]
            visible = ([baseline] if baseline else []) + remaining[:RECENT_PER_CATEGORY]
        render_cards(markdown, visible, source_available)

    index = "".join(json.dumps(atom, ensure_ascii=False) + "\n" for atom in ordered)
    SKILL_OUT.parent.mkdir(parents=True, exist_ok=True)
    SKILL_OUT.write_bytes("\n".join(markdown).encode("utf-8"))
    JSONL_OUT.write_bytes(index.encode("utf-8"))
    print(f"완료: {len(atoms)}개 카드 → {SKILL_OUT.relative_to(ROOT)}, {JSONL_OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="잘못된 카드가 있으면 생성물을 유지하고 실패합니다.")
    parser.add_argument("--require-sources", action="store_true", help="저장소 안에 원본 파일이 없으면 실패합니다.")
    args = parser.parse_args()
    raise SystemExit(build(strict=args.strict, require_sources=args.require_sources))
