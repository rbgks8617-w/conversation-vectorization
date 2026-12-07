import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path


class BuildKnowledgeSkillTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.atoms = self.root / "docs" / "atoms"
        self.atoms.mkdir(parents=True)
        self.scripts = self.root / "scripts"
        self.scripts.mkdir()
        source = Path(__file__).resolve().parents[1] / "scripts"
        for filename in ("build_knowledge_skill.py", "search_atoms.py"):
            shutil.copyfile(source / filename, self.scripts / filename)
        self.outputs = (
            self.atoms / "index.jsonl",
            self.root / "skills" / "conversation-vectorization" / "SKILL.md",
        )
        self.write_card("ARCH-01", "격리 경로\nIPC 허용 목록")

    def write_card(self, atom_id, text, status="확정"):
        (self.atoms / f"{atom_id}.txt").write_text(
            f"[{atom_id} | {status} | docs/ARCHITECTURE.md] {text}\n", encoding="utf-8"
        )

    def run_script(self, script, *args):
        return subprocess.run(
            [sys.executable, "-X", "utf8", str(self.scripts / script), *args],
            cwd=self.atoms,
            capture_output=True,
            encoding="utf-8",
            timeout=10,
        )

    def run_build(self, *args):
        return self.run_script("build_knowledge_skill.py", "--strict", *args)

    def records(self):
        return [json.loads(line) for line in self.outputs[0].read_text(encoding="utf-8").splitlines()]

    def test_creates_utf8_outputs_and_rebuilds_identically(self):
        result = self.run_build()
        self.assertEqual(result.returncode, 0, result.stderr)
        index, skill = (output.read_bytes() for output in self.outputs)
        atom = json.loads(index)
        self.assertEqual(atom["text"], "격리 경로 IPC 허용 목록")
        self.assertEqual(atom["char_count"], len(atom["text"]))
        self.assertEqual(atom["content_hash"], sha256(atom["text"].encode("utf-8")).hexdigest()[:16])
        self.assertIs(atom["active"], True)
        self.assertIn("원본 문서 없음", skill.decode("utf-8"))
        self.assertEqual(self.run_build().returncode, 0)
        self.assertEqual(tuple(output.read_bytes() for output in self.outputs), (index, skill))

    def test_invalid_cards_fail_without_replacing_outputs(self):
        self.assertEqual(self.run_build().returncode, 0)
        before = tuple(output.read_bytes() for output in self.outputs)
        for card in (
            "[SEC-01 | 확정 | docs/PRIVACY.md] 한 줄\n둘\n셋\n넷\n",
            "[SEC-01 |   | docs/PRIVACY.md] 상태가 비어 있음\n",
            "[SEC-01 | 검토함 | docs/PRIVACY.md] 허용되지 않은 상태\n",
            "[SEC-01 | 확정 | ../PRIVACY.md] 저장소 외부 원본\n",
            "[ARCH-01 | 확정 | docs/OTHER.md] 중복 ID\n",
        ):
            with self.subTest(card=card):
                (self.atoms / "invalid.txt").write_text(card, encoding="utf-8")
                self.assertEqual(self.run_build().returncode, 1)
                self.assertEqual(tuple(output.read_bytes() for output in self.outputs), before)

    def test_strict_secrets_and_email_fail_without_printing_values(self):
        self.assertEqual(self.run_build().returncode, 0)
        before = tuple(output.read_bytes() for output in self.outputs)
        for prefix, payload in (
            ("ghp_", "FAKE12345678"),
            ("sk-", "FauxToken123" * 3),
            ("sk-proj-", "Synthetic_Key-Tag" * 3),
            ("AIza", "synthetic123"),
            ("Bearer ", "test.J1J2J3"),
            ("Bearer ", "eyJfake.synthetic.signature"),
            ("Authorization: Bearer ", "syntheticopaque"),
        ):
            with self.subTest(prefix=prefix):
                value = prefix + payload
                self.write_card("SEC-01", f"테스트 값 {value}")
                result = self.run_build()
                self.assertEqual(result.returncode, 1)
                self.assertIn("민감정보", result.stderr)
                self.assertNotIn(value, result.stdout + result.stderr)
                self.assertEqual(tuple(output.read_bytes() for output in self.outputs), before)

        email = "sample" + "@example.invalid"
        self.write_card("SEC-01", f"[테스트] {email}")
        result = self.run_build()
        self.assertEqual(result.returncode, 1)
        self.assertIn("민감정보", result.stderr)
        self.assertNotIn(email, result.stdout + result.stderr)
        self.assertEqual(tuple(output.read_bytes() for output in self.outputs), before)

        self.write_card("SEC-01", "정상 본문")
        for value in ("ghp_" + "FAKE12345678", email):
            with self.subTest(kind="sensitive filename"):
                card = self.atoms / f"DEC-1_{value}.txt"
                card.write_text("테스트", encoding="utf-8")
                result = self.run_build()
                self.assertEqual(result.returncode, 1)
                self.assertIn("<카드명 마스킹>", result.stderr)
                self.assertNotIn(value, result.stdout + result.stderr)
                self.assertEqual(tuple(output.read_bytes() for output in self.outputs), before)
                card.unlink()

    def test_strict_accepts_technical_prose_and_code_paths(self):
        self.write_card(
            "SEC-01",
            "task-runner와 risk-management는 src/sk-runtime-helper.ts에서 실행한다.\n"
            "Bearer authentication은 Authorization: Bearer <token> 형태를 사용한다.\n"
            "packages/@scope/runtime-v2의 sk-component는 request-routing을 담당한다.",
        )
        result = self.run_build()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("sk-runtime-helper.ts", self.records()[1]["text"])
        self.assertEqual(result.stderr, "")

    def test_require_sources_is_independent_of_strict(self):
        self.assertEqual(self.run_build().returncode, 0)
        before = tuple(output.read_bytes() for output in self.outputs)
        result = self.run_script("build_knowledge_skill.py", "--require-sources")
        self.assertEqual(result.returncode, 1)
        self.assertIn("원본 문서 없음", result.stderr)
        self.assertEqual(tuple(output.read_bytes() for output in self.outputs), before)

        (self.root / "docs" / "ARCHITECTURE.md").write_text("Architecture", encoding="utf-8")
        result = self.run_build("--require-sources")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("원본 문서 없음", self.outputs[1].read_text(encoding="utf-8"))

    def test_numeric_order_and_statuses_with_inactive_card_kept_in_jsonl(self):
        statuses = ("확정", "제안", "미결정", "예정", "진행", "검증", "차단", "폐기")
        numbers = (2, 3, 5, 7, 10, 12, 19, 30)
        for number, status in zip(numbers, statuses):
            self.write_card(f"DEC-{number}", "고유 결정사항", status)
        self.assertEqual(self.run_build().returncode, 0)
        records = self.records()[1:]
        self.assertEqual([atom["id"] for atom in records], [f"DEC-{number}" for number in numbers])
        self.assertEqual([atom["status"] for atom in records], list(statuses))
        self.assertEqual([atom["active"] for atom in records], [True] * 7 + [False])
        skill = self.outputs[1].read_text(encoding="utf-8")
        self.assertLess(skill.index("`DEC-2`"), skill.index("`DEC-10`"))
        self.assertNotIn("`DEC-30`", skill)
        self.assertIn("폐기 카드 1개", skill)

    def test_content_hash_ignores_whitespace_and_unicode_composition(self):
        self.write_card("DEC-2", "Cafe\u0301\t  분리\n처리")
        self.assertEqual(self.run_build().returncode, 0)
        before = self.records()[1]
        self.write_card("DEC-2", "Café 분리 처리", status="제안")
        self.assertEqual(self.run_build().returncode, 0)
        after = self.records()[1]
        self.assertEqual(after["text"], "Café 분리 처리")
        self.assertEqual(after["char_count"], len(after["text"]))
        self.assertEqual(before["content_hash"], after["content_hash"])
        self.write_card("DEC-2", "Café 통합 처리")
        self.assertEqual(self.run_build().returncode, 0)
        self.assertNotEqual(before["content_hash"], self.records()[1]["content_hash"])

    def test_compact_skill_keeps_recent_cards_and_full_index(self):
        for number in range(1, 50):
            self.write_card(f"DEC-{number}", "검색할 계획")
        self.assertEqual(self.run_build().returncode, 0)
        skill = self.outputs[1].read_text(encoding="utf-8")
        self.assertIn("`DEC-1`", skill)
        self.assertIn("`DEC-47`", skill)
        self.write_card("SEC-1", "별도 보안 정책")
        self.assertEqual(self.run_build().returncode, 0)
        skill = self.outputs[1].read_text(encoding="utf-8")
        self.assertIn("결정사항 (활성 49개)", skill)
        self.assertIn("`DEC-1`", skill)
        self.assertLess(skill.index("`DEC-49`"), skill.index("`DEC-48`"))
        self.assertIn("`SEC-1`", skill)
        self.assertNotIn("`DEC-47`", skill)
        self.assertIn("scripts/search_atoms.py", skill)
        self.assertEqual(len(self.records()), 51)
        search = self.run_script("search_atoms.py", "DEC-47", "--json", "--top-k", "1")
        self.assertEqual(search.returncode, 0, search.stderr)
        self.assertEqual(json.loads(search.stdout)[0]["id"], "DEC-47")

    def test_compact_skill_prioritizes_blockers_and_baselines_without_duplicates(self):
        for number in range(10, 56):
            self.write_card(f"DEC-{number}", "계획 카드")
        self.write_card("ARCH-00", "제안 카드", "제안")
        self.write_card("ARCH-02", "후속 구조 결정")
        self.write_card("ARCH-12", "진행 중인 구조 변경", "진행")
        self.write_card("ARCH-99", "최신 구조 차단", "차단")
        self.write_card("SEC-00", "보안 기준")
        for number in range(1, 7):
            self.write_card(f"SEC-{number}", "보안 차단", "차단")
        self.write_card("SEC-9", "폐기된 카드", "폐기")

        self.assertEqual(self.run_build().returncode, 0)
        skill = self.outputs[1].read_text(encoding="utf-8")
        sections = dict(section.split("\n", 1) for section in skill.split("\n## ")[1:])

        def card_ids(section):
            return re.findall(r"^- \*\*`([^`]+)`", section, flags=re.MULTILINE)

        self.assertEqual(
            card_ids(sections["우선 확인할 차단 카드"]),
            ["ARCH-99", "SEC-1", "SEC-2", "SEC-3", "SEC-4"],
        )
        self.assertLess(skill.index("## 우선 확인할 차단 카드"), skill.index("## 결정사항 (활성"))
        self.assertEqual(card_ids(sections["아키텍처 (활성 5개)"]), ["ARCH-01", "ARCH-12", "ARCH-02"])
        self.assertEqual(card_ids(sections["보안 · 개인정보 (활성 7개)"]), ["SEC-00", "SEC-6", "SEC-5"])
        self.assertEqual(len(card_ids(skill)), len(set(card_ids(skill))))
        self.assertNotIn("`SEC-9`", skill)
        self.assertIn("SEC-9", [atom["id"] for atom in self.records()])
        self.assertEqual(self.run_build().returncode, 0)
        self.assertEqual(self.outputs[1].read_text(encoding="utf-8"), skill)

    def test_search_ranks_phrase_supports_filters_and_formats(self):
        self.write_card("DEC-2", "회의 저장 규칙 확인")
        self.write_card("DEC-3", "회의 전 규칙을 저장한다")
        self.write_card("DEC-4", "회의 저장 초안", "예정")
        self.write_card("DEC-10", "회의 저장 규칙 예전 버전", "폐기")
        self.write_card("SEC-01", "회의 저장 파일 보호")
        self.assertEqual(self.run_build().returncode, 0)

        result = self.run_script("search_atoms.py", "회의", "저장", "--category", "DEC", "--json", "--top-k", "2")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([row["id"] for row in json.loads(result.stdout)], ["DEC-2", "DEC-4"])

        result = self.run_script("search_atoms.py", "회의 저장", "--category", "결정사항", "--status", "예정")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("DEC-4 [예정]", result.stdout)
        self.assertNotIn("SEC-01", result.stdout)

        result = self.run_script("search_atoms.py", "--status", "폐기", "--json")
        self.assertEqual(json.loads(result.stdout), [])
        result = self.run_script("search_atoms.py", "--status", "폐기", "--include-inactive", "--json")
        self.assertEqual([row["id"] for row in json.loads(result.stdout)], ["DEC-10"])

    def test_search_errors_do_not_echo_index_content(self):
        result = self.run_script("search_atoms.py", "--json")
        self.assertEqual(result.returncode, 1)
        result = self.run_script("search_atoms.py", "--top-k", "0")
        self.assertEqual(result.returncode, 2)
        self.outputs[0].write_text("invalid JSONL marker\n", encoding="utf-8")
        result = self.run_script("search_atoms.py", "--json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("1번째 줄", result.stderr)
        self.assertNotIn("invalid JSONL marker", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
