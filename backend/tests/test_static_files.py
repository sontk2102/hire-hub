from app import main


def test_safe_static_file_blocks_path_traversal(tmp_path, monkeypatch):
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html>HireHub</html>")
    (tmp_path / "secret.txt").write_text("secret")
    monkeypatch.setattr(main, "STATIC_DIR", static_dir)

    assert main.safe_static_file("index.html") is not None
    assert main.safe_static_file("../secret.txt") is None
    assert main.safe_static_file("../../etc/passwd") is None
    assert main.safe_static_file("") is None
