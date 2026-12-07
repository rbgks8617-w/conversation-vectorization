# 대화 벡터화

대화의 결정과 후속 작업을 1~3줄짜리 카드로 정리하고, 에이전트 스킬과 벡터 DB에 투입할 JSONL을 표준 Python 3으로 생성합니다.

1. [스킬](skills/conversation-vectorization/SKILL.md)의 카드 작성 절차를 확인합니다.
2. UTF-8 카드를 `docs/atoms/`에 추가합니다. 첫 줄은 `[ID | 상태 | 원본경로] 요약` 형식입니다.
3. 저장소 루트에서 `python scripts/build_knowledge_skill.py --strict`를 실행합니다.

JSONL은 카드별 `text`와 원본 경로, 상태를 담습니다. 저장소의 [예시 원문](docs/examples/sample-conversation.md)은 형식을 설명하는 가상 대화입니다.

## 검색과 증분 임베딩

```powershell
python scripts/search_atoms.py 회의 --category DEC --status 확정 --top-k 5
python scripts/search_atoms.py --include-inactive --json
```

검색은 키워드를 모두 포함한 카드를 찾고 본문에 연속으로 일치하는 결과를 먼저 표시합니다. `--include-inactive`를 켜면 폐기된 카드도 조회할 수 있습니다. 카드가 50개를 넘으면 스킬 상단에 차단 카드 최대 5개를 ID 숫자순으로 표시합니다. 각 카테고리에는 활성 건수, 번호가 가장 작은 확정 카드 1개, 이미 표시된 카드를 제외한 번호가 가장 큰 활성 카드 최대 2개가 나옵니다.

- `text`는 공백을 한 칸으로 접고 Unicode NFC로 정규화합니다. `content_hash`는 정규화된 본문의 UTF-8 SHA-256 앞 16자리이며, `char_count`는 정규화된 본문의 유니코드 문자 수입니다.
- 증분 처리에서 카드 `id`로 레코드를 찾고 `content_hash`가 바뀐 활성 카드의 임베딩만 다시 생성합니다. 원본 경로·상태 같은 메타데이터 변경과 `active: false`로 바뀐 카드는 별도로 동기화합니다.
- 빌드에 `--require-sources`를 붙이면 저장소 내 원본 파일의 존재를 검사합니다. `--strict`는 흔한 토큰·API 키·이메일 패턴을 검사합니다. 카드에 실데이터를 넣기 전에는 내용도 직접 확인하세요.
