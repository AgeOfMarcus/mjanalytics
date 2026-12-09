import base64
import datetime
import json
import os

import firebase_admin
from firebase_admin import credentials, firestore
from flask import Flask, jsonify, redirect, render_template, request, session
from flask_cors import CORS

"""Originally written by @rafrafraf and later maintained by @MarcusWeinberger."""


def from_env(name: str):
    enc = os.getenv(name)
    if enc:
        dec = base64.b64decode(enc).decode()
        conf = json.loads(dec)
        return credentials.Certificate(conf)
    return None


firebase_app = firebase_admin.initialize_app(from_env("CREDS"))
db = firestore.client(app=firebase_app)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")
app.config["JSONIFY_PRETTYPRINT_REGULAR"] = False
app.config["JSON_SORT_KEYS"] = False

CORS(app)


def hit_collection(domain: str):
    return db.collection("domains").document(domain).collection("hits")


def get_hits(domain: str, start: int | None = None, end: int | None = None) -> list[dict]:
    hits = hit_collection(domain)
    if start is not None:
        hits = hits.where("Timestamp", ">=", start)
    if end is not None:
        hits = hits.where("Timestamp", "<=", end)

    documents = []
    for document in hits.stream():
        hit = document.to_dict() or {}
        hit.setdefault("ID", document.id)
        documents.append(hit)
    return documents


def matches_filter(hit: dict, key: str, op: str, expected) -> bool:
    actual = hit.get(key)
    if actual is None or expected is None:
        return False
    if op == "=":
        return actual == expected
    if op == "!=":
        return actual != expected
    if op == ">=":
        return actual >= expected
    if op == "<=":
        return actual <= expected
    return False


@app.route("/")
def app_index():
    return redirect("https://analytics.marcusj.org/analytics.marcusj.org")


@app.route("/<domain>")
def app_get(domain):
    return render_template("base.html", home=(domain == "analytics.marcusj.org"))


@app.route("/getAllVisits/<domain>")
def getAllVisits(domain):
    visits = sum(
        1
        for hit in get_hits(domain)
        if hit.get("Referrer") is not None and hit["Domain"] != hit["Referrer"]
    )
    return jsonify({"visits": [{"visits": visits}]})


@app.route("/daterange", methods=["GET"])
def daterange():
    data = dict(request.args or request.json or request.get_json() or request.form)
    domain = data["domain"]
    d1 = int(data["d1"])
    d2 = int(data["d2"])

    if not db.collection("domains").document(domain).get().exists:
        return jsonify({"status": 404, "message": "domain not found"})

    graph_by_timestamp = {}
    info_counts = {}
    for hit in get_hits(domain, d1, d2):
        timestamp = hit["Timestamp"]
        graph = graph_by_timestamp.setdefault(
            timestamp,
            {"Timestamp": timestamp, "views": 0, "visits": 0},
        )
        graph["views"] += 1
        if hit.get("Referrer") is not None and hit["Domain"] != hit["Referrer"]:
            graph["visits"] += 1

        info_key = tuple(
            hit.get(key)
            for key in ("Route", "Browser", "Location", "Device", "Referrer")
        )
        info_counts[info_key] = info_counts.get(info_key, 0) + 1

    graph = sorted(graph_by_timestamp.values(), key=lambda row: row["Timestamp"])
    info = [
        {
            **dict(
                zip(
                    ("Route", "Browser", "Location", "Device", "Referrer"),
                    values,
                )
            ),
            "Counter": count,
        }
        for values, count in info_counts.items()
    ]
    return jsonify({"status": 200, "graph": graph, "info": info})


@app.route("/analytics.js")
def app_analytics():
    return render_template("analytics.js")


@app.route("/setsession", methods=["POST"])
def app_setsession():
    session["user"] = request.form["user"]
    session["user_id"] = request.form["user_id"]
    return redirect(request.form.get("callback", "https://analytics.marcusj.org/analytics.marcusj.org"))


@app.route("/clearsession")
def app_clearsession():
    session.clear()
    return redirect(request.args.get("callback", "https://analytics.marcusj.org/analytics.marcusj.org"))


@app.route("/tos")
def app_tos():
    return "coming soon"


@app.route("/privacy")
def app_privacy():
    return "coming soon"


@app.route("/api/hit", methods=["POST"])
def api_hit():
    data = dict(request.form or request.json or request.get_json())
    domain = data["Domain"]
    domain_ref = db.collection("domains").document(domain)
    if not domain_ref.get().exists:
        domain_ref.set({"Domain": domain})

    hit_ref = domain_ref.collection("hits").document()
    hit_ref.set(
        {
            "ID": hit_ref.id,
            "Domain": domain,
            "Route": data["Route"],
            "Timestamp": int(
                datetime.datetime.now()
                .replace(minute=0, second=0, microsecond=0)
                .timestamp()
            ),
            "Browser": data.get("Browser"),
            "Location": data.get("Location"),
            "Device": data.get("Device"),
            "Referrer": data.get("Referrer"),
        }
    )
    return "ok"


@app.route("/api/<domain>/query", methods=["POST"])
def api_domain_query(domain):
    valid_keys = ["ID", "Route", "Timestamp", "Browser", "Location", "Device", "Referrer"]
    valid_operators = ["=", ">=", "<=", "!="]
    queries = request.json or request.get_json() or []
    filters = []
    for query in queries:
        try:
            if query["key"] in valid_keys and query["op"] in valid_operators:
                filters.append((query["key"], query["op"], query["val"]))
        except (KeyError, TypeError) as error:
            print(f"[!] err formatting query: {error}. Query: {query}")

    hits = get_hits(domain)
    return jsonify(
        [
            hit
            for hit in hits
            if all(matches_filter(hit, key, op, expected) for key, op, expected in filters)
        ]
    )


@app.route("/api/getdomains")
def api_getdomains():
    domains = [
        {"Domain": document.to_dict().get("Domain", document.id)}
        for document in db.collection("domains").stream()
    ]
    return jsonify({"domains": domains})
