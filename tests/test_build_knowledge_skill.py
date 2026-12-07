import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class BuildKnowledgeSkillTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.atoms = self.root / "docs" / "atoms"
        self.atoms.mkdir(parents=True)
        relative_script = Path("scripts") / "build_knowledge_skill.py"
        self.script = self.root / relative_script
        self.script.parent.mkdir()
        shutil.copyfile(Path(__file__).resolve().parents[1] / relative_script, self.script)
        self.outputs = (
            self.atoms / "index.jsonl",
            self.root / "skills" / "conversation-vectorization" / "SKILL.md",
        )
        (self.atoms / "ARCH-01.txt").write_text(
            "[ARCH-01 | 확정 | docs/ARCHITECTURE.md] 격리 경로\nIPC 허용 목록\n",
            encoding="utf-8",
        )

    def run_build(self):
        return subprocess.run(
            [sys.executable, "-X", "utf8", str(self.script), "--strict"],
            cwd=self.atoms,
            capture_output=True,
            encoding="utf-8",
            timeout=10,
        )

    def test_creates_utf8_outputs_and_rebuilds_identically(self):
        result = self.run_build()
        self.assertEqual(result.returncode, 0, result.stderr)
        index, skill = (output.read_bytes() for output in self.outputs)
        self.assertEqual(json.loads(index)["text"], "격리 경로 IPC 허용 목록")
        self.assertIn("원본 문서 없음", skill.decode("utf-8"))
        self.assertEqual(self.run_build().returncode, 0)
        self.assertEqual(tuple(output.read_bytes() for output in self.outputs), (index, skill))

    def test_invalid_cards_fail_without_replacing_outputs(self):
        self.assertEqual(self.run_build().returncode, 0)
        before = tuple(output.read_bytes() for output in self.outputs)
        for card in (
            "[SEC-01 | 확정 | docs/PRIVACY.md] 한 줄\n둘\n셋\n넷\n",
            "[SEC-01 |   | docs/PRIVACY.md] 상태가 비어 있음\n",
            "[SEC-01 | 확정 | ../PRIVACY.md] 저장소 외부 원본\n",
            "[ARCH-01 | 확정 | docs/OTHER.md] 중복 ID\n",
        ):
            with self.subTest(card=card):
                (self.atoms / "invalid.txt").write_text(card, encoding="utf-8")
                self.assertEqual(self.run_build().returncode, 1)
                self.assertEqual(tuple(output.read_bytes() for output in self.outputs), before)


if __name__ == "__main__":
    unittest.main()
