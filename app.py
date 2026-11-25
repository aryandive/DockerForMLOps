import os
import time
import psycopg
import joblib

from pathlib import Path
from flask import Flask, jsonify, request
from psycopg.rows import dict_row

app = Flask(__name__)

MODEL_PATH = Path(__file__).resolve().parent / "model.joblib"
model = joblib.load(MODEL_PATH)
SPECIES = ["setosa", "versicolor", "virginica"]

DATABASE_URL = os.environ["DATABASE_URL"]


def get_connection():
    return psycopg.connect(
        DATABASE_URL,
        row_factory=dict_row,
        connect_timeout=3,
    )


def initialize_database():
    for attempt in range(10):
        try:
            with get_connection() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS notes (
                        id SERIAL PRIMARY KEY,
                        content TEXT NOT NULL
                    )
                """)
            print("Database initialized successfully.")
            return
        except psycopg.OperationalError:
            if attempt == 9:
                raise
            print("Waiting for PostgreSQL...")
            time.sleep(2)


@app.route("/")
def home():
    return {"message": "Flask + PostgreSQL API is running"}


@app.route("/health")
def health():
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
        return {"status": "healthy", "database": "connected"}
    except psycopg.Error:
        return {"status": "unhealthy", "database": "disconnected"}, 503


@app.route("/notes", methods=["GET"])
def get_notes():
    with get_connection() as conn:
        notes = conn.execute(
            "SELECT id, content FROM notes ORDER BY id"
        ).fetchall()
    return jsonify(notes)


@app.route("/notes", methods=["POST"])
def create_note():
    data = request.get_json(silent=True) or {}
    content = data.get("content")

    if not isinstance(content, str) or not content.strip():
        return {"error": "A non-empty content field is required"}, 400

    with get_connection() as conn:
        note = conn.execute(
            "INSERT INTO notes (content) VALUES (%s) RETURNING id, content",
            (content.strip(),),
        ).fetchone()

    return jsonify(note), 201

@app.route("/predict", methods=["POST"])
def predict():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON object"}, 400

    features = data.get("features")

    if (
        not isinstance(features, list)
        or len(features) != 4
        or any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            for value in features
        )
    ):
        return {"error": "features must be a list of four numbers"}, 400

    prediction = int(model.predict([features])[0])

    return jsonify({
        "prediction": prediction,
        "species": SPECIES[prediction]
    })


if __name__ == "__main__":
    initialize_database()
    app.run(host="0.0.0.0", port=5000)

