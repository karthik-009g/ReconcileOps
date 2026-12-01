"""Unit tests for scripts/scan_secrets.py (unittest & pytest compatible)."""
import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import scan_secrets  # noqa: E402


class ScanSecretsTests(unittest.TestCase):
    def test_gemini_token_positive_detection(self) -> None:
        token = ("AI" + "za" + "A1_-" + ("0" * 31)).encode("ascii")
        self.assertEqual(scan_secrets.findings(token), ["gemini_token"])
        self.assertEqual(
            scan_secrets.findings(b"GEMINI_API_KEY=" + token + b"\n"),
            ["gemini_token"],
        )
        self.assertEqual(
            scan_secrets.findings(b'const cfg = { key: "' + token + b'" };'),
            ["gemini_token"],
        )

    def test_other_credential_patterns_positive(self) -> None:
        groq = ("g" + "sk_" + "A" * 40).encode("ascii")
        openai = ("s" + "k-proj-" + "B" * 36).encode("ascii")
        github = ("g" + "hp_" + "C" * 36).encode("ascii")
        aws = ("A" + "KIA" + "0" * 16).encode("ascii")
        pem = ("-----BEGIN " + "PRIVATE KEY-----").encode("ascii")
        self.assertEqual(scan_secrets.findings(groq), ["provider_token"])
        self.assertEqual(scan_secrets.findings(openai), ["openai_token"])
        self.assertEqual(scan_secrets.findings(github), ["github_token"])
        self.assertEqual(scan_secrets.findings(aws), ["aws_access_key"])
        self.assertEqual(scan_secrets.findings(pem), ["private_key"])

    def test_negative_controls_and_env_example(self) -> None:
        short_gemini = ("AI" + "za" + "0" * 34).encode("ascii")
        prefixed_gemini = ("xAI" + "za" + "0" * 35).encode("ascii")
        self.assertEqual(scan_secrets.findings(b"GEMINI_API_KEY=\nGROQ_API_KEY=\n"), [])
        self.assertEqual(scan_secrets.findings(short_gemini), [])
        self.assertEqual(scan_secrets.findings(prefixed_gemini), [])
        env_example = ROOT / ".env.example"
        self.assertTrue(env_example.is_file())
        self.assertEqual(scan_secrets.findings(env_example.read_bytes()), [])

    def _init_git_repo(self, repo: Path) -> None:
        subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)

    def _git_add(self, repo: Path, rel_path: str) -> None:
        subprocess.run(
            ["git", "-C", str(repo), "add", rel_path],
            check=True,
            capture_output=True,
        )

    def test_scan_refuses_tracked_env_and_tracked_secret(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self._init_git_repo(repo)
            (repo / ".env.example").write_text("GEMINI_API_KEY=\nGROQ_API_KEY=\n", encoding="utf-8")
            (repo / "app.py").write_text("print('ok')\n", encoding="utf-8")
            self._git_add(repo, ".env.example")
            self._git_add(repo, "app.py")

            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertTrue(scan_secrets.scan(repo, None))

            (repo / ".env").write_text("GEMINI_API_KEY=\n", encoding="utf-8")
            self._git_add(repo, ".env")
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertFalse(scan_secrets.scan(repo, None))
            self.assertIn("TRACKED_ENV", buf.getvalue())

            subprocess.run(
                ["git", "-C", str(repo), "rm", "--cached", "-f", ".env"],
                check=True,
                capture_output=True,
            )
            (repo / "app.py").write_text(
                "KEY = '" + ("AI" + "za" + "Z" * 35) + "'\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertFalse(scan_secrets.scan(repo, None))
            self.assertIn("gemini_token", buf.getvalue())

    def test_scan_build_inside_and_outside_repo_root(self) -> None:
        token_text = "AI" + "za" + "M" * 35
        with tempfile.TemporaryDirectory() as repo_tmp, tempfile.TemporaryDirectory() as ext_tmp:
            repo = Path(repo_tmp)
            self._init_git_repo(repo)
            (repo / ".env.example").write_text("GEMINI_API_KEY=\n", encoding="utf-8")
            self._git_add(repo, ".env.example")

            in_build = repo / "dist"
            in_build.mkdir()
            (in_build / "bundle.js").write_text("console.log('clean');\n", encoding="utf-8")

            ext_build = Path(ext_tmp)
            (ext_build / "chunk.js").write_text("console.log('clean');\n", encoding="utf-8")

            with redirect_stdout(io.StringIO()):
                self.assertTrue(scan_secrets.scan(repo, in_build))
                self.assertTrue(scan_secrets.scan(repo, ext_build))

            (in_build / "bundle.js").write_text(
                f"window.k='{token_text}';\n", encoding="utf-8"
            )
            buf_in = io.StringIO()
            with redirect_stdout(buf_in):
                self.assertFalse(scan_secrets.scan(repo, in_build))
            self.assertIn("gemini_token", buf_in.getvalue())

            (ext_build / "chunk.js").write_text(
                f"export const k='{token_text}';\n", encoding="utf-8"
            )
            buf_ext = io.StringIO()
            with redirect_stdout(buf_ext):
                self.assertFalse(scan_secrets.scan(repo, ext_build))
            self.assertIn("gemini_token", buf_ext.getvalue())


if __name__ == "__main__":
    unittest.main()
