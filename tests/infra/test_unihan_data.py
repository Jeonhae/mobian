import gzip
import json
import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BUILD_SCRIPT = PROJECT_ROOT / "scripts" / "build_unihan_data.py"


def run_build(zip_path: Path, output: Path, *extra_args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(BUILD_SCRIPT),
            "--input",
            str(zip_path),
            "--output",
            str(output),
            "--source-version",
            "test-version",
            *extra_args,
        ],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )


def read_output(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def test_build_script_creates_expected_data(tmp_path):
    zip_path = tmp_path / "Unihan.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr(
            "Unihan_Readings.txt",
            "U+3EB7\tkMandarin\txù\nU+3EB7\tkDefinition\t(same as 珬) a kind of jade\n",
        )
        archive.writestr(
            "Unihan_IRGSources.txt",
            "U+3EB7\tkTotalStrokes\t9\nU+3EB7\tkRSUnicode\t96.4-6\n",
        )
    output = tmp_path / "unihan.json.gz"
    result = run_build(zip_path, output, "--source-url", "https://example.test/Unihan.zip")
    assert result.returncode == 0, result.stderr
    data = read_output(output)
    assert data["meta"]["source_version"] == "test-version"
    assert data["meta"]["source_url"] == "https://example.test/Unihan.zip"
    assert data["meta"]["source"] == "Unihan"
    assert data["meta"]["license"]
    assert data["meta"]["generated_at"]
    assert data["entries"]["㺷"] == {
        "char": "㺷",
        "readings": ["xù"],
        "definitions": ["(same as 珬) a kind of jade"],
        "total_strokes": 9,
        "radical_stroke": "96.4-6",
    }


def test_build_script_skips_malformed_lines_and_incomplete_records(tmp_path):
    zip_path = tmp_path / "Unihan.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr(
            "Unihan_Readings.txt",
            "\n".join(
                [
                    "# comment line",
                    "U+3EB7\tkMandarin\txù",
                    "U+3EB7\tkDefinition\t(same as 珬) a kind of jade",
                    "not-a-codepoint\tkMandarin\tyù",
                    "U+ZZZZ\tkMandarin\tyù",
                    "U+4E00\tkMandarin",
                    "U+4E01\tkMandarin\tdīng",
                    "U+4E01\tkDefinition\tnail",
                    "U+4E02\tkDefinition\tonly a definition",
                    "U+4E03\tkMandarin\tqī",
                    "U+4E03\tkDefinition\tseven",
                ]
            )
            + "\n",
        )
        archive.writestr(
            "Unihan_IRGSources.txt",
            "\n".join(
                [
                    "U+3EB7\tkTotalStrokes\t9",
                    "U+3EB7\tkRSUnicode\t96.5",
                    "U+4E01\tkTotalStrokes\tnot-a-number",
                    "U+4E03\tkTotalStrokes\t2",
                    "U+4E03\tkRSUnicode\t1.1",
                ]
            )
            + "\n",
        )
    output = tmp_path / "unihan.json.gz"
    result = run_build(zip_path, output)
    assert result.returncode == 0, result.stderr
    entries = read_output(output)["entries"]
    assert set(entries) == {"㺷", "丁", "七"}
    assert entries["㺷"]["total_strokes"] == 9
    assert "total_strokes" not in entries["丁"]
    assert entries["七"]["definitions"] == ["seven"]


def test_build_includes_reading_only_and_skips_definition_only(tmp_path):
    zip_path = tmp_path / "Unihan.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr(
            "Unihan_Readings.txt",
            "U+20003\tkMandarin\tqí\nU+4E00\tkDefinition\tonly definition\n",
        )
        archive.writestr("Unihan_IRGSources.txt", "")
    output = tmp_path / "unihan.json.gz"
    result = run_build(zip_path, output)
    assert result.returncode == 0, result.stderr
    data = read_output(output)
    assert data["entries"]["\U00020003"]["readings"]
    assert data["entries"]["\U00020003"]["definitions"] == []
    assert "一" not in data["entries"]


def test_real_data_has_reading_only_entry():
    from mobian.infra.unihan import UnihanDictionary

    entry = UnihanDictionary().lookup("\U00020003")
    assert entry is not None
    assert entry.readings
    assert entry.definitions == ()


def test_real_data_keeps_known_complete_entry():
    from mobian.infra.unihan import UnihanDictionary

    entry = UnihanDictionary().lookup("㺷")
    assert entry is not None
    assert "xù" in entry.readings
    assert entry.definitions


def test_real_unihan_contains_jue_char():
    from mobian.infra.unihan import UnihanDictionary

    entry = UnihanDictionary().lookup("㺷")
    assert entry is not None
    assert "xù" in entry.readings
    assert any("jade" in definition.lower() for definition in entry.definitions)


def test_real_data_matches_documented_coverage():
    data_path = PROJECT_ROOT / "src" / "mobian" / "data" / "unihan.json.gz"
    entries = read_output(data_path)["entries"]
    assert len(entries) == 44355
    extension_b_plus = [char for char in entries if 0x20000 <= ord(char) <= 0x2FFFF]
    assert len(extension_b_plus) == 16289


def test_unicode_license_file_is_bundled():
    license_path = PROJECT_ROOT / "src" / "mobian" / "data" / "LICENSE-Unicode.txt"
    assert license_path.is_file()
    text = license_path.read_text(encoding="utf-8")
    assert "UNICODE LICENSE V3" in text


def test_build_script_reports_non_utf8_member(tmp_path):
    zip_path = tmp_path / "Unihan.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("Unihan_Readings.txt", b"\xff\xfe\x00")
        archive.writestr("Unihan_IRGSources.txt", "U+3EB7\tkTotalStrokes\t9\n")
    output = tmp_path / "unihan.json.gz"
    result = run_build(zip_path, output)
    assert result.returncode == 1
    assert "UTF-8" in result.stderr
    assert not output.exists()
