from threading import Thread
from urllib.request import urlopen

from tfviz.__main__ import create_server


def test_serves_every_site_file():
    with create_server(0) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            for name in (
                "",
                "app.js",
                "style.css",
                "parser_core.py",
                "diff.py",
                "risk.py",
                "configuration.py",
                "report.py",
                "views.py",
                "bridge.py",
                "compact.py",
                "worker.js",
                "examples/platform.tfstate",
                "examples/platform-drifted.tfstate",
                "examples/upgrade-aws-v3.tfstate",
                "examples/upgrade-aws-v5.tfstate",
            ):
                with urlopen(f"http://127.0.0.1:{server.server_port}/{name}") as response:
                    assert response.status == 200
        finally:
            server.shutdown()
