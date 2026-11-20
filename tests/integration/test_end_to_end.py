import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from mobian.infra.llm_client import LLMClient, LLMConfig
from mobian.infra.tsv_repository import TSVRepository
from mobian.services.lookup_service import LookupService
from mobian.services.notebook_service import NotebookService

RESPONSE = {
    "choices": [
        {
            "message": {
                "content": json.dumps(
                    {
                        "char": "龘",
                        "readings": [
                            {"pinyin": "dá", "homophones": ["达"], "meanings": ["龙飞之貌"]}
                        ],
                        "classical_examples": ["龘龘，龙行貌。"],
                        "variants": [],
                        "proper_name_reading": "",
                    },
                    ensure_ascii=False,
                )
            }
        }
    ]
}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        body = json.dumps(RESPONSE).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def test_lookup_then_save_then_update_dedupes(tmp_path: Path):
    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base_url = f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
        client = LLMClient(LLMConfig(base_url, "fake", "sk-test"), timeout=5)
        lookup = LookupService(client, prepare=lambda p: p)
        entry = lookup.lookup_single(b"fake-png")
        notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
        notebook.save_entries([entry])
        notebook.save_entries([entry])
        rows = notebook.list_rows()
        assert len(rows) == 1
        assert rows[0]["字"] == "龘"
        assert rows[0]["现代义项"] == "dá：龙飞之貌"
    finally:
        server.shutdown()
