"""Unit and CLI tests for the wordfreq package."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from wordfreq.cli import count_words, format_table, main

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    path = tmp_path / "sample.txt"
    path.write_text("Apple banana apple, cherry! Banana apple.", encoding="utf-8")
    return path


def _set_stdin(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))


def test_count_words_basic_ranking() -> None:
    text = "Apple banana apple, cherry! Banana apple."
    assert count_words(text) == [("apple", 3), ("banana", 2), ("cherry", 1)]


def test_count_words_lowercases_by_default() -> None:
    assert count_words("Apple APPLE apple") == [("apple", 3)]


def test_count_words_preserves_case_when_ignore_case_false() -> None:
    assert count_words("Apple apple APPLE", ignore_case=False) == [
        ("APPLE", 1),
        ("Apple", 1),
        ("apple", 1),
    ]


def test_count_words_tokenizes_alphanumeric_runs_only() -> None:
    assert count_words("don't") == [("don", 1), ("t", 1)]


def test_count_words_breaks_ties_alphabetically() -> None:
    assert count_words("pear apple pear fig apple kiwi") == [
        ("apple", 2),
        ("pear", 2),
        ("fig", 1),
        ("kiwi", 1),
    ]


def test_count_words_tie_order_ignores_input_order() -> None:
    assert count_words("zeta alpha") == [("alpha", 1), ("zeta", 1)]
    assert count_words("alpha zeta") == [("alpha", 1), ("zeta", 1)]


def test_count_words_min_len_filters_short_words() -> None:
    assert count_words("a bb ccc bb", min_len=2) == [("bb", 2), ("ccc", 1)]


def test_count_words_top_limits_rows() -> None:
    assert count_words("a a b", top=1) == [("a", 2)]


def test_count_words_top_zero_returns_no_rows() -> None:
    assert count_words("a a b", top=0) == []


@pytest.mark.parametrize("min_len", [0, -1])
def test_count_words_rejects_min_len_below_one(min_len: int) -> None:
    with pytest.raises(ValueError, match="min_len must be >= 1"):
        count_words("a", min_len=min_len)


def test_count_words_rejects_negative_top() -> None:
    with pytest.raises(ValueError, match="top must be >= 0"):
        count_words("a", top=-1)


def test_format_table_empty_returns_empty_string() -> None:
    assert format_table([]) == ""


def test_cli_top_and_min_len(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sample = tmp_path / "sample.txt"
    sample.write_text("to be or not to be that is the question", encoding="utf-8")
    rc = main([str(sample), "--min-len", "3", "--top", "2"])
    assert rc == 0
    out = capsys.readouterr().out
    assert out.strip().splitlines() == ["not\t1", "question\t1"]


def test_cli_reads_stdin_by_default(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_stdin(monkeypatch, "b a b")
    assert main([]) == 0
    assert capsys.readouterr().out == "b\t2\na\t1\n"


def test_cli_dash_path_reads_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_stdin(monkeypatch, "b a b")
    assert main(["-"]) == 0
    assert capsys.readouterr().out == "b\t2\na\t1\n"


def test_cli_tie_breaking(sample: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sample.write_text("pear apple pear fig apple kiwi", encoding="utf-8")
    assert main([str(sample)]) == 0
    assert capsys.readouterr().out == "apple\t2\npear\t2\nfig\t1\nkiwi\t1\n"


def test_cli_lowercases_by_default(
    sample: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sample.write_text("Apple apple", encoding="utf-8")
    assert main([str(sample)]) == 0
    assert capsys.readouterr().out == "apple\t2\n"


def test_cli_case_sensitive_keeps_original_case(
    sample: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sample.write_text("Apple apple", encoding="utf-8")
    assert main([str(sample), "--case-sensitive"]) == 0
    assert capsys.readouterr().out == "Apple\t1\napple\t1\n"


def test_cli_top_zero_succeeds_with_no_rows(
    sample: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(sample), "--top", "0"]) == 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    "extra_args",
    [
        ["--top", "-1"],
        ["--min-len", "0"],
        ["--min-len", "-2"],
        ["--top", "abc"],
        ["--bogus"],
    ],
)
def test_cli_invalid_arguments_exit_2(
    sample: Path, capsys: pytest.CaptureFixture[str], extra_args: list[str]
) -> None:
    assert main([str(sample), *extra_args]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err != ""


def test_cli_missing_file_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "does-not-exist.txt"
    assert main([str(missing)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err != ""


def test_cli_invalid_utf8_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    binary = tmp_path / "binary.txt"
    binary.write_bytes(b"\xff\xfe\x00")
    assert main([str(binary)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err != ""


def test_tsv_output_ends_with_single_newline(
    sample: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(sample)]) == 0
    assert capsys.readouterr().out == "apple\t3\nbanana\t2\ncherry\t1\n"


def test_empty_tsv_output_prints_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="utf-8")
    assert main([str(empty)]) == 0
    assert capsys.readouterr().out == ""


def test_json_output_ends_with_single_newline(
    sample: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(sample), "--json"]) == 0
    out = capsys.readouterr().out
    assert out.endswith("\n")
    assert not out.endswith("\n\n")
    assert json.loads(out) == [
        {"word": "apple", "count": 3},
        {"word": "banana", "count": 2},
        {"word": "cherry", "count": 1},
    ]


def test_json_empty_result_prints_empty_array(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_stdin(monkeypatch, "")
    assert main(["--json"]) == 0
    assert capsys.readouterr().out == "[]\n"


def test_json_top_zero_prints_empty_array(
    sample: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(sample), "--json", "--top", "0"]) == 0
    assert capsys.readouterr().out == "[]\n"


def test_python_m_wordfreq_reads_stdin() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "wordfreq", "--top", "1"],
        input="b a b",
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout == "b\t2\n"


def test_python_m_wordfreq_json_output() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "wordfreq", "--json"],
        input="b a b",
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout == ('[{"word": "b", "count": 2}, {"word": "a", "count": 1}]\n')


def test_python_m_wordfreq_missing_file_exits_2(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "wordfreq", str(tmp_path / "missing.txt")],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        check=False,
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr != ""
