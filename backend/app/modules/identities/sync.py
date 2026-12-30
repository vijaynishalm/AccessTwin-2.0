"""Manual, transactional synchronization. No startup or scheduled execution."""
import argparse
from getpass import GetPassWarning, getpass
from uuid import UUID, uuid4
import warnings

from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from app.core.config import DatabaseSettings
from app.core.database import build_engine
from app.modules.organizations.models import Organization
from . import models as m
from .connector import Keycloak, REALM, SyncError
from .inventory import collect


def history(org):
    return select(m.Snapshot).where(m.Snapshot.organization_id == org).order_by(
        m.Snapshot.published_at.desc(), m.Snapshot.snapshot_id.desc())


def lock(session, org):
    if not session.scalar(select(func.pg_try_advisory_xact_lock(
            func.hashtextextended(str(org), 0)))):
        raise SyncError("Synchronization already running")


def signatures(rows):
    return {frozenset(row.items()) for row in rows}


def synchronize(session, org, api, *, dry_run=False, allow_removals=None, demo_usernames=False):
    """Caller owns a fresh transaction. Acquire the lock before the first HTTP call."""
    lock(session, org)
    realm = session.scalar(select(Organization.keycloak_realm).where(
        Organization.id == org).with_for_update(read=True))
    if realm != REALM:
        raise SyncError("Organization does not match the configured realm")
    previous = session.scalar(history(org).limit(1))
    if allow_removals and (not previous or previous.snapshot_id != allow_removals):
        raise SyncError("Stale removal acknowledgment")

    graph = collect(api, demo_usernames=demo_usernames)
    repeat = collect(api, demo_usernames=demo_usernames)
    for model, rows in graph.items():
        current = signatures(rows)
        if len(current) != len(rows) or current != signatures(repeat[model]):
            raise SyncError("Inconsistent inventory reads")
        if previous and not allow_removals:
            # Compare graph edges and IDs, allowing label and enabled-state changes.
            keys = [c for c in model.__table__.columns if c.name not in
                    {"organization_id", "snapshot_id", "name", "enabled", "display_label"}]
            old = session.execute(select(*keys).where(
                model.organization_id == org, model.snapshot_id == previous.snapshot_id))
            values = {tuple(row[c.name] for c in keys) for row in rows}
            if any(tuple(row) not in values for row in old):
                raise SyncError(f"Review removals in {model.__tablename__} against {previous.snapshot_id}")

    services = sum(u["service_client_id"] is not None for u in graph[m.Identity])
    counts = dict(humans=len(graph[m.Identity]) - services, services=services,
                  clients=len(graph[m.Client]), groups=len(graph[m.Group]), roles=len(graph[m.Role]))
    if not dry_run:
        scope = dict(organization_id=org, snapshot_id=uuid4())
        session.execute(insert(m.Snapshot.__table__), {**scope, **counts})
        for model, rows in graph.items():
            for start in range(0, len(rows), 500):
                session.execute(insert(model.__table__),
                                [{**scope, **row} for row in rows[start:start + 500]])
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--organization", required=True, type=UUID)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--demo-usernames", action="store_true",
                        help="Use fictional usernames as labels only in accesstwin-demo-tech")
    parser.add_argument("--allow-removals", type=UUID, metavar="PREVIOUS_SNAPSHOT")
    args = parser.parse_args()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            api = Keycloak(getpass("accesstwin-sync client secret: "))
        engine = build_engine(DatabaseSettings())
        try:
            with Session(engine) as session, session.begin():
                counts = synchronize(session, args.organization, api, dry_run=args.dry_run,
                                     demo_usernames=args.demo_usernames,
                                     allow_removals=args.allow_removals)
        finally:
            engine.dispose()
        print("Dry run" if args.dry_run else "Published", counts)
        return 0
    except SyncError as error:
        print("Synchronization failed.", error)
    except (Exception, KeyboardInterrupt):
        print("Synchronization failed. Check configuration and database availability.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
