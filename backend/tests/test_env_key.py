"""GROQ key loading: quoted/placeholder/missing .env, no restart needed."""
import config


def test_key_reread_from_env_file(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BACKEND_DIR", tmp_path)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert config.env_file_found() is False
    assert config.groq_api_key() == ""
    (tmp_path / ".env").write_text('GROQ_API_KEY="gsk_dummy"\n')
    assert config.env_file_found() is True
    assert config.groq_api_key() == "gsk_dummy"  # quotes stripped, live re-read
    (tmp_path / ".env").write_text("GROQ_API_KEY=your_groq_api_key_here\n")
    assert config.groq_api_key() == ""  # placeholder = not configured
