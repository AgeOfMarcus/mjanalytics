import base64
import json
import logging
import os

import firebase_admin
from firebase_admin import credentials, firestore
import pymysql
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()

pymysql.install_as_MySQLdb()


BATCH_SIZE = 400
HIT_FIELDS = (
    "ID",
    "Domain",
    "Route",
    "Timestamp",
    "Browser",
    "Location",
    "Device",
    "Referrer",
)


def from_env(name: str):
    enc = os.getenv(name)
    if enc:
        dec = base64.b64decode(enc).decode()
        conf = json.loads(dec)
        return credentials.Certificate(conf)
    return None


def flush_batch(batch, pending_writes: int, db):
    if pending_writes:
        batch.commit()
    return db.batch(), 0


def migrate_domains(connection, db) -> tuple[int, int]:
    rows = connection.execution_options(stream_results=True).execute(
        text("SELECT ID, Domain, `User` FROM domains")
    ).mappings()
    batch = db.batch()
    pending_writes = 0
    migrated = 0
    skipped = 0

    try:
        for row in rows:
            domain = row["Domain"]
            if not isinstance(domain, str) or not domain.strip():
                logging.warning(
                    "Skipping SQL domain row %s because Domain is empty",
                    row["ID"],
                )
                skipped += 1
                continue
            domain_data = {"Domain": domain}
            if row["User"] is not None:
                domain_data["User"] = row["User"]
            batch.set(
                db.collection("domains").document(domain),
                domain_data,
                merge=True,
            )
            pending_writes += 1
            migrated += 1
            if pending_writes >= BATCH_SIZE:
                batch, pending_writes = flush_batch(batch, pending_writes, db)
    finally:
        rows.close()

    flush_batch(batch, pending_writes, db)
    return migrated, skipped


def migrate_hits(connection, db) -> tuple[int, int]:
    columns = ", ".join(f"`{field}`" for field in HIT_FIELDS)
    rows = connection.execution_options(stream_results=True).execute(
        text(f"SELECT {columns} FROM hits ORDER BY ID")
    ).mappings()
    batch = db.batch()
    pending_writes = 0
    migrated = 0
    skipped = 0

    try:
        for row in rows:
            domain = row["Domain"]
            if not isinstance(domain, str) or not domain.strip():
                logging.warning(
                    "Skipping SQL hit %s because Domain is empty",
                    row["ID"],
                )
                skipped += 1
                continue
            hit_data = {field: row[field] for field in HIT_FIELDS}
            hit_ref = (
                db.collection("domains")
                .document(domain)
                .collection("hits")
                .document(str(row["ID"]))
            )
            batch.set(hit_ref, hit_data)
            pending_writes += 1
            migrated += 1
            if pending_writes >= BATCH_SIZE:
                batch, pending_writes = flush_batch(batch, pending_writes, db)
    finally:
        rows.close()

    flush_batch(batch, pending_writes, db)
    return migrated, skipped


def main():
    db_uri = os.getenv("DB_URI")
    if not db_uri:
        raise RuntimeError("DB_URI must contain the old SQLAlchemy database URL")

    firebase_app = firebase_admin.initialize_app(from_env("CREDS"))
    db = firestore.client(app=firebase_app)
    engine = create_engine(db_uri)

    try:
        with engine.connect() as connection:
            domain_count, skipped_domains = migrate_domains(connection, db)
            hit_count, skipped_hits = migrate_hits(connection, db)
    finally:
        engine.dispose()

    print(
        f"Migrated {domain_count} domain rows and {hit_count} hits to Firestore; "
        f"skipped {skipped_domains} domain rows and {skipped_hits} hits with empty Domain values."
    )


if __name__ == "__main__":
    main()
