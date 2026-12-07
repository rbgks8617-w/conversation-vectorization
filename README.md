# 대화 벡터화

대화의 결정과 후속 작업을 1~3줄짜리 카드로 정리하고, 에이전트 스킬과 벡터 DB에 투입할 JSONL을 표준 Python 3으로 생성합니다.

1. [스킬](skills/conversation-vectorization/SKILL.md)의 카드 작성 절차를 확인합니다.
2. UTF-8 카드를 `docs/atoms/`에 추가합니다. 첫 줄은 `[ID | 상태 | 원본경로] 요약` 형식입니다.
3. 저장소 루트에서 `python scripts/build_knowledge_skill.py --strict`를 실행합니다.

JSONL은 카드별 `text`와 원본 경로, 상태를 담습니다. 저장소의 [예시 원문](docs/examples/sample-conversation.md)은 형식을 설명하는 가상 대화입니다.
