# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import providers
from providers import ChatError, Settings, list_models, parse_keys, recent, server_url, stream


class Fake(BaseHTTPRequestHandler):
    seen, status, events, location = [], 200, [], None

    def log_message(self, *args):
        pass

    def answer(self, kind, data):
        self.send_response(Fake.status)
        if Fake.location:
            self.send_header("Location", Fake.location)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        Fake.seen.append((self.path, dict(self.headers), None))
        self.answer("application/json", json.dumps({"data": [{"id": "models/chat-b"}, {"id": "chat-a"}, {"id": "text-embed"}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Fake.seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
        if Fake.status != 200:
            return self.answer("application/json", json.dumps({"error": {"message": "bad secret-key-1 here"}}).encode())
        self.answer("text/event-stream", b"".join(b"data: " + (e if isinstance(e, bytes) else json.dumps(e).encode()) + b"\n\n" for e in Fake.events))


class Chat(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/v1"
        services = {k: v._replace(url=self.url) if v.url else v for k, v in providers.SERVICES.items()}
        patch = mock.patch.dict(providers.SERVICES, services)
        patch.start()
        self.addCleanup(patch.stop)
        Fake.seen, Fake.status, Fake.events, Fake.location = [], 200, [], None
        self.settings = Settings(self.root)
        self.settings.keys = {"claude": "secret-key-1", "mistral": "secret-key-1", "custom.url": self.url}
        self.settings.models = {"custom": "local"}
        self.ask = [{"role": "user", "content": "Hi"}]

    def test_claude_and_openai_streams(self):
        Fake.events = [{"type": "message_start"}, {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Hé"}},
                       {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "llo"}},
                       {"type": "message_delta", "delta": {"stop_reason": "end_turn"}}, {"type": "message_stop"}]
        self.assertEqual("".join(stream(self.settings, "claude", self.ask)), "Héllo")
        path, headers, body = Fake.seen[-1]
        self.assertEqual((path, headers["x-api-key"], headers["anthropic-version"]), ("/v1/messages", "secret-key-1", "2023-06-01"))
        self.assertNotIn("authorization", headers)
        self.assertEqual(body["messages"], self.ask)
        Fake.events = [{"choices": [{"delta": {"content": "Salut"}}]}, {"choices": [{"delta": {}, "finish_reason": "length"}]}, b"[DONE]"]
        self.assertIn("Salut\n[Reply cut", "".join(stream(self.settings, "mistral", self.ask)))
        self.assertEqual(Fake.seen[-1][0], "/v1/chat/completions")
        self.assertEqual(Fake.seen[-1][1]["authorization"], "Bearer secret-key-1")
        "".join(stream(self.settings, "custom", self.ask))
        self.assertNotIn("authorization", Fake.seen[-1][1])

    def test_failures_are_reported_without_the_key(self):
        for status, words in ((401, "not accepted"), (429, "limit"), (404, "model"), (503, "busy")):
            Fake.status = status
            with self.assertRaises(ChatError) as caught:
                list(stream(self.settings, "claude", self.ask))
            self.assertIn(words, str(caught.exception))
            self.assertNotIn("secret-key-1", str(caught.exception))
        Fake.status = 200
        Fake.events = [{"choices": [{"delta": {"content": "Half"}}]}]
        with self.assertRaisesRegex(ChatError, "interrupted"):
            list(stream(self.settings, "mistral", self.ask))

    def test_redirects_never_receive_the_key(self):
        Fake.status, Fake.location = 307, self.url + "/elsewhere"
        with self.assertRaises(ChatError):
            list(stream(self.settings, "claude", self.ask))
        with self.assertRaises(ChatError):
            list_models(self.settings, "mistral")
        self.assertEqual(len(Fake.seen), 2)

    def test_models_and_context(self):
        self.assertEqual(list_models(self.settings, "mistral"), ["chat-a", "chat-b"])
        turns = [{"role": r, "content": str(i)} for i in range(15) for r in ("user", "assistant")]
        kept = recent(turns + self.ask)
        self.assertEqual((kept[0]["role"], kept[-1]["content"]), ("user", "Hi"))
        self.assertLessEqual(len(kept), providers.HISTORY)

    def test_keys_file_and_private_storage(self):
        card = self.root / "ai"
        card.mkdir()
        (card / "keys.txt").write_text("\ufeffClaude = abc\r\n# mistral = no\nother = x\nmistral = has space\ncustom.url = http://example.com/v1\n")
        settings = Settings(self.root / "none")
        self.assertEqual(settings.load_card([card, self.root / "missing"]), {"claude"})
        self.assertEqual(settings.load_card([card]), set())
        self.assertFalse(settings.save())
        self.assertTrue(self.settings.save())
        self.assertEqual((self.root / "settings.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual(Settings(self.root).keys, self.settings.keys)
        self.assertEqual(parse_keys("claude=" + "x" * 600), {})

    def test_plain_http_stays_on_the_local_network(self):
        for good in ("http://192.168.1.20:11434/v1/", "https://example.com/v1", "http://pc.local/v1"):
            self.assertTrue(server_url(good))
        for bad in ("http://example.com/v1", "ftp://10.0.0.1", "https://a:b@example.com", "file:///etc/passwd", "http://8.8.8.8"):
            self.assertEqual(server_url(bad), "")


if __name__ == "__main__":
    unittest.main()
