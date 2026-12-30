"""Every reference carries the organization and snapshot keys."""
from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.modules.organizations.models import Organization  # register FK target


def ref(table, column):
    return sa.ForeignKeyConstraint(
        ["organization_id", "snapshot_id", column],
        [f"sync_{table}.{key}" for key in ("organization_id", "snapshot_id", "id")],
    )


def snapshot_fk():
    return sa.ForeignKeyConstraint(
        ["organization_id", "snapshot_id"],
        ["identity_snapshots.organization_id", "identity_snapshots.snapshot_id"],
    )


class Snapshot(Base):
    __tablename__ = "identity_snapshots"
    __table_args__ = (
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.Index("ix_snapshot_latest", "organization_id", "published_at", "snapshot_id"),
    )
    organization_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    published_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())
    humans: Mapped[int] = mapped_column(sa.Integer())
    services: Mapped[int] = mapped_column(sa.Integer())
    groups: Mapped[int] = mapped_column(sa.Integer())
    clients: Mapped[int] = mapped_column(sa.Integer())
    roles: Mapped[int] = mapped_column(sa.Integer())


class Client(Base):
    __tablename__ = "sync_clients"
    __table_args__ = (
        snapshot_fk(),
        sa.UniqueConstraint("organization_id", "snapshot_id", "name"),
    )
    organization_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    id: Mapped[str] = mapped_column(sa.String(255), primary_key=True)
    name: Mapped[str] = mapped_column(sa.String(255))


class Identity(Base):
    __tablename__ = "sync_identities"
    __table_args__ = (
        snapshot_fk(),
        ref("clients", "service_client_id"),
        sa.UniqueConstraint("organization_id", "snapshot_id", "service_client_id"),
    )
    organization_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    id: Mapped[str] = mapped_column(sa.String(255), primary_key=True)
    enabled: Mapped[bool] = mapped_column(sa.Boolean())
    display_label: Mapped[str | None] = mapped_column(sa.String(255))
    service_client_id: Mapped[str | None] = mapped_column(sa.String(255))


class Group(Base):
    __tablename__ = "sync_groups"
    __table_args__ = (
        snapshot_fk(),
        ref("groups", "parent_id"),
    )
    organization_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    id: Mapped[str] = mapped_column(sa.String(255), primary_key=True)
    name: Mapped[str] = mapped_column(sa.String(255))
    parent_id: Mapped[str | None] = mapped_column(sa.String(255))


class Role(Base):
    __tablename__ = "sync_roles"
    __table_args__ = (
        snapshot_fk(),
        ref("clients", "client_id"),
    )
    organization_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    id: Mapped[str] = mapped_column(sa.String(255), primary_key=True)
    name: Mapped[str] = mapped_column(sa.String(255))
    client_id: Mapped[str | None] = mapped_column(sa.String(255))


class Membership(Base):
    __tablename__ = "sync_memberships"
    __table_args__ = (
        ref("identities", "identity_id"),
        ref("groups", "group_id"),
    )
    organization_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    identity_id: Mapped[str] = mapped_column(sa.String(255), primary_key=True)
    group_id: Mapped[str] = mapped_column(sa.String(255), primary_key=True)


class GroupRole(Base):
    __tablename__ = "sync_group_roles"
    __table_args__ = (
        ref("groups", "group_id"),
        ref("roles", "role_id"),
    )
    organization_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    group_id: Mapped[str] = mapped_column(sa.String(255), primary_key=True)
    role_id: Mapped[str] = mapped_column(sa.String(255), primary_key=True)


class Composite(Base):
    __tablename__ = "sync_composites"
    __table_args__ = (
        ref("roles", "role_id"),
        ref("roles", "child_id"),
    )
    organization_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    role_id: Mapped[str] = mapped_column(sa.String(255), primary_key=True)
    child_id: Mapped[str] = mapped_column(sa.String(255), primary_key=True)


class IdentityRole(Base):
    __tablename__ = "sync_identity_roles"
    __table_args__ = (
        ref("identities", "identity_id"),
        ref("roles", "role_id"),
    )
    organization_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(sa.Uuid(), primary_key=True)
    identity_id: Mapped[str] = mapped_column(sa.String(255), primary_key=True)
    role_id: Mapped[str] = mapped_column(sa.String(255), primary_key=True)
    direct: Mapped[bool] = mapped_column(sa.Boolean())
    inherited: Mapped[bool] = mapped_column(sa.Boolean())
