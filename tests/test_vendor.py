import hashlib

import pytest
from vendor import fetch


def test_keeps_a_download_only_if_its_hash_matches(tmp_path):
    source = tmp_path / "lib.js"
    source.write_bytes(b"code")
    good = hashlib.sha256(b"code").hexdigest()
    fetch(tmp_path / "ok", {"lib.js": (source.as_uri(), good)})
    assert (tmp_path / "ok/lib.js").read_bytes() == b"code"
    with pytest.raises(SystemExit):
        fetch(tmp_path / "bad", {"lib.js": (source.as_uri(), "0" * 64)})
    assert not (tmp_path / "bad/lib.js").exists()
