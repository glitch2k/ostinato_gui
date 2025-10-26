#!/usr/bin/env python3
"""
Flask API entrypoint for the Ostinato GUI project.
Serves the web interface and provides endpoints to validate,
send, stop, and get stats for packet streams.
"""

import os
from flask import Flask, jsonify, request, send_from_directory

# Try enabling CORS if flask_cors is installed, otherwise skip gracefully
try:
    from flask_cors import CORS
    CORS_AVAILABLE = True
except ImportError:
    CORS_AVAILABLE = False

# Import local modules using explicit relative paths
from packet_ui.validators import validate_packet_spec
from packet_ui.ostinato_client import PacketEngine


# --------------------------------------------------------------------
# Flask app setup
# --------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "packet_ui", "web")

app = Flask(__name__, static_folder=STATIC_DIR)
if CORS_AVAILABLE:
    CORS(app)


# --------------------------------------------------------------------
# Engine (Ostinato or mock)
# --------------------------------------------------------------------
_engine = None
def get_engine():
    """Return singleton PacketEngine instance."""
    global _engine
    if _engine is None:
        _engine = PacketEngine(host=os.environ.get("OSTINATO_HOST", "127.0.0.1"))
    return _engine


# --------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------
@app.route("/")
def serve_ui():
    """Serve the web UI."""
    return send_from_directory(STATIC_DIR, "index.html")


@app.route("/api/validate_packet", methods=["POST"])
def api_validate_packet():
    """Validate packet spec before sending."""
    data = request.get_json(force=True, silent=False)
    result = validate_packet_spec(data or {})
    code = 200 if result["status"] == "success" else 400
    return jsonify(result), code


@app.route("/api/send_packet", methods=["POST"])
def api_send_packet():
    """Send packet stream request to Ostinato engine."""
    data = request.get_json(force=True, silent=False)
    validation = validate_packet_spec(data or {})
    if validation["status"] != "success":
        return jsonify(validation), 400

    eng = get_engine()
    result = eng.start_stream(data)
    code = 200 if result.get("status") == "success" else 500
    return jsonify(result), code


@app.route("/api/stop_packet", methods=["POST"])
def api_stop_packet():
    """Stop an existing packet stream."""
    data = request.get_json(force=True, silent=False)
    name = (data or {}).get("stream_name")
    if not name:
        return jsonify({"status": "failure", "message": "stream_name is required"}), 400

    eng = get_engine()
    result = eng.stop_stream(name)
    code = 200 if result.get("status") == "success" else 400
    return jsonify(result), code


@app.route("/api/get_stats", methods=["POST"])
def api_get_stats():
    """Get current transmission stats."""
    data = request.get_json(force=True, silent=False)
    name = (data or {}).get("stream_name")
    if not name:
        return jsonify({"status": "failure", "message": "stream_name is required"}), 400

    eng = get_engine()
    result = eng.get_stats(name)
    code = 200 if result.get("status") == "success" else 404
    return jsonify(result), code


# --------------------------------------------------------------------
# Entrypoint
# --------------------------------------------------------------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5080))
    print(f"\n🚀 Ostinato GUI API running on http://localhost:{port}/")
    print(f"📁 Serving static UI from: {STATIC_DIR}")
    app.run(host="0.0.0.0", port=port, debug=True)
