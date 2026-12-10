"""Tes offline: pembaca backend/.env."""

import os

from cekdulu.settings import load_env


def test_load_env_tidak_menimpa_variabel_terminal(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# komentar\nCEKDULU_TES_A=dari_file\nCEKDULU_TES_B='kutip'\nCEKDULU_TES_C=\n")
    monkeypatch.setenv("CEKDULU_TES_A", "dari_terminal")
    monkeypatch.delenv("CEKDULU_TES_B", raising=False)
    monkeypatch.delenv("CEKDULU_TES_C", raising=False)

    load_env(env)

    assert os.environ["CEKDULU_TES_A"] == "dari_terminal"
    assert os.environ["CEKDULU_TES_B"] == "kutip"
    assert "CEKDULU_TES_C" not in os.environ      # nilai kosong diabaikan
    monkeypatch.delenv("CEKDULU_TES_B")


def test_tanpa_file_env_tidak_error(tmp_path):
    load_env(tmp_path / "tidak-ada.env")
