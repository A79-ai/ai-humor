"""Local review server - the 15-minutes-a-day surface.

The one non-negotiable design point: BLIND FIRST. The joke and your rating
come before the judge's rating is revealed. If you see the judge's number
first you will anchor on it, and the disagreement signal - the only thing
that actually improves the system - quietly degrades to noise.

Every keystroke maps to an action so a batch of 30 can be worked through
quickly:
  1-5 (and shift for half-points)  rate
  Enter                            confirm / next
  c                                add critique (only prompted on disagreement)
  s                                skip
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template, request

from .store import Store


def create_app(store_path: str | Path, batch_size: int = 30) -> Flask:
    app = Flask(__name__, template_folder="templates")
    store = Store(store_path)

    @app.route("/")
    def index():
        return render_template("review.html")

    @app.route("/api/batch")
    def batch():
        """Unreviewed, non-discarded jokes, best-guess-first.

        Sorted by the judge's rating descending so the most promising land
        first while attention is freshest - but the rating itself is not
        sent to the client until after the user commits their own.
        """
        pending = [
            r for r in store.all()
            if r.get("status") == "judged" and r.get("rating") is None
        ]
        pending.sort(key=lambda r: (r.get("predicted_rating") or 0), reverse=True)
        out = [
            {
                "id": r["id"],
                "text": r["text"],
                "source": r.get("source"),
                "source_url": r.get("source_url"),
            }
            for r in pending[:batch_size]
        ]
        return jsonify({"jokes": out, "remaining": len(pending)})

    @app.route("/api/reveal/<joke_id>")
    def reveal(joke_id: str):
        """The judge's verdict - only fetched after the user has rated."""
        for r in store.all():
            if r["id"] == joke_id:
                return jsonify({
                    "predicted_rating": r.get("predicted_rating"),
                    "predicted_reasoning": r.get("predicted_reasoning"),
                    "predicted_channel": r.get("predicted_channel"),
                    "predicted_confidence": r.get("predicted_confidence"),
                    "tags": r.get("tags") or [],
                })
        return jsonify({"error": "not found"}), 404

    @app.route("/api/rate", methods=["POST"])
    def rate():
        data = request.get_json(force=True)
        joke_id = data.get("id")
        patch: dict[str, Any] = {
            "rating": data.get("rating"),
            "status": "reviewed",
        }
        if data.get("reasoning"):
            patch["reasoning"] = data["reasoning"]
        if data.get("tags"):
            patch["tags"] = data["tags"]
        n = store.update({joke_id: patch})
        return jsonify({"ok": bool(n)})

    @app.route("/api/skip", methods=["POST"])
    def skip():
        data = request.get_json(force=True)
        n = store.update({data.get("id"): {"status": "skipped"}})
        return jsonify({"ok": bool(n)})

    @app.route("/api/stats")
    def stats():
        return jsonify(store.stats())

    return app


def serve(store_path: str | Path, port: int = 5151, batch_size: int = 30) -> None:
    app = create_app(store_path, batch_size)
    print(f"\n  Review UI: http://127.0.0.1:{port}\n")
    app.run(port=port, debug=False)
