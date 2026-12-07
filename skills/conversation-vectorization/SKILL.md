---
name: conversation-vectorization
description: "사용자가 제공한 대화에서 결정과 후속 작업을 압축 카드로 추출하고, 검색과 벡터 DB 입력에 사용할 JSONL을 생성한다."
---

# 대화 벡터화

이 파일은 `scripts/build_knowledge_skill.py`로 생성합니다.

## 대화에서 카드 만들기

1. 사용자가 제공하고 재사용을 허용한 대화에서 결정, 제안, 미해결 항목, 후속 작업을 구분하세요.
2. 항목 하나를 카드 하나로 만들고 고유 ID를 붙이세요. 첫 줄을 `[ID | 상태 | 원본경로]`로 시작하고, 원문 의미를 유지하면서 1~3줄로 요약하세요.
3. 원본 경로는 저장소 기준 상대 경로를 쓰세요. 카드에는 원문 재사용에 필요한 요점만 남기고 인증정보와 개인 식별정보는 제외하세요.
4. `docs/atoms/`에 UTF-8 텍스트로 저장하고 저장소 루트에서 `python scripts/build_knowledge_skill.py --strict`를 실행하세요.

## 생성된 카드 인덱스

상세 근거는 각 카드의 원본에서 확인하세요. `docs/atoms/index.jsonl`의 `text`가 이후 임베딩에 사용할 입력입니다.

## 결정사항

- **`DEC-01`** (확정) · 원본 `docs/examples/sample-conversation.md`
  - 팀 회의 기록은 UTF-8 텍스트로 저장한다.

## 후속 작업

- **`ACT-01`** (예정) · 원본 `docs/examples/sample-conversation.md`
  - 기록 담당자가 다음 회의 전에 샘플 기록 한 건을 변환해 검색 결과를 확인한다.
