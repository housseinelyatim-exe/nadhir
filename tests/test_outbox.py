"""The box's store-and-forward queue (box/outbox.py) against the real API on a local port."""

import threading
import unittest

from werkzeug.serving import make_server

from _env import TMP, api, auth, db, reading, tenancy

import outbox  # box/outbox.py


class Server:
    """The real Flask API, on 127.0.0.1, that can be stopped and started again on the same port."""

    def __init__(self):
        self.port = None
        self.start()

    def start(self):
        self.srv = make_server("127.0.0.1", self.port or 0, api.app, threaded=True)
        self.port = self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"


class Outbox(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = db()
        cls.made = tenancy.onboard(d, "Cut Co", "Kairouan", "k@k", "password-cut-1", auth.set_user)
        cls.server = Server()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def setUp(self):
        self.logs = []
        self.box = outbox.Outbox(TMP / f"outbox-{self._testMethodName}.db", self.server.url,
                                 {"X-Device-Token": self.made["token"]}, self.logs.append)

    def stored(self):
        return db().execute("SELECT COUNT(*), COUNT(DISTINCT client_ref) FROM readings WHERE site_id = ?",
                            (self.made["site_id"],)).fetchone()

    def test_nothing_is_lost_during_a_cut(self):
        before = self.stored()[0]
        for i in range(3):
            self.box.put("/api/readings", reading(60 + i))
        self.assertEqual(self.box.flush(), (3, True))
        self.server.stop()                                             # internet cut
        for i in range(5):
            self.box.put("/api/readings", reading(70 + i))
        self.assertEqual(self.box.flush(), (0, False))
        self.assertEqual(self.box.pending(), 5)                        # kept on the box
        self.assertFalse(self.box.online)
        self.server.start()                                            # back
        self.assertEqual(self.box.flush(), (5, True))
        self.assertEqual(self.box.pending(), 0)
        total, distinct = self.stored()
        self.assertEqual(total - before, 8)
        self.assertEqual(total, distinct)                              # no duplicates
        values = [r[0] for r in db().execute(
            "SELECT ir.value FROM instrument_readings ir JOIN readings r USING (reading_id) "
            "WHERE r.site_id = ? ORDER BY r.reading_id DESC LIMIT 5", (self.made["site_id"],))][::-1]
        self.assertEqual(values, [70, 71, 72, 73, 74])                  # in order

    def test_malformed_message_is_dropped_not_blocking(self):
        self.box.put("/api/readings", {"bad": "reading"})
        self.box.put("/api/readings", reading(80))
        self.assertEqual(self.box.flush(), (1, True))
        self.assertEqual(self.box.pending(), 0)
        self.assertTrue(any("dropped" in line for line in self.logs))

    def test_refused_token_keeps_messages(self):
        bad = outbox.Outbox(TMP / "outbox-badtoken.db", self.server.url, {"X-Device-Token": "wrong"}, self.logs.append)
        bad.put("/api/readings", reading(81))
        self.assertEqual(bad.flush(), (0, False))
        self.assertEqual(bad.pending(), 1)                             # kept: the token can be fixed

    def test_queue_has_a_ceiling_but_keeps_alerts(self):
        old = outbox.MAX_READINGS
        outbox.MAX_READINGS = 3
        try:
            self.box.put("/api/alerts", {"alert": "kept"})
            for i in range(6):
                self.box.put("/api/readings", reading(i))
            paths = [r[0] for r in self.box._db().execute("SELECT path FROM outbox ORDER BY id")]
            self.assertEqual(paths.count("/api/readings"), 3)
            self.assertIn("/api/alerts", paths)
        finally:
            outbox.MAX_READINGS = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
