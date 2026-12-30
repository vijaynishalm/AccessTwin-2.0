"""Scoped Keycloak inventory."""
import sqlalchemy as sa
from alembic import op

revision = "0002_identity_snapshots"
down_revision = "0001_organizations"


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


def upgrade():
    op.create_table(
        "identity_snapshots",
        sa.Column("organization_id", sa.Uuid(), primary_key=True),
        sa.Column("snapshot_id", sa.Uuid(), primary_key=True),
        sa.Column("published_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("humans", sa.Integer(), nullable=False),
        sa.Column("services", sa.Integer(), nullable=False),
        sa.Column("groups", sa.Integer(), nullable=False),
        sa.Column("clients", sa.Integer(), nullable=False),
        sa.Column("roles", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
    )
    op.create_index("ix_snapshot_latest", "identity_snapshots",
                    ["organization_id", "published_at", "snapshot_id"])
    op.create_table(
        "sync_clients",
        sa.Column("organization_id", sa.Uuid(), primary_key=True),
        sa.Column("snapshot_id", sa.Uuid(), primary_key=True),
        sa.Column("id", sa.String(255), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        snapshot_fk(),
        sa.UniqueConstraint("organization_id", "snapshot_id", "name"),
    )
    op.create_table(
        "sync_identities",
        sa.Column("organization_id", sa.Uuid(), primary_key=True),
        sa.Column("snapshot_id", sa.Uuid(), primary_key=True),
        sa.Column("id", sa.String(255), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("display_label", sa.String(255), nullable=True),
        sa.Column("service_client_id", sa.String(255)),
        snapshot_fk(),
        ref("clients", "service_client_id"),
        sa.UniqueConstraint("organization_id", "snapshot_id", "service_client_id"),
    )
    op.create_table(
        "sync_groups",
        sa.Column("organization_id", sa.Uuid(), primary_key=True),
        sa.Column("snapshot_id", sa.Uuid(), primary_key=True),
        sa.Column("id", sa.String(255), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("parent_id", sa.String(255)),
        snapshot_fk(),
        ref("groups", "parent_id"),
    )
    op.create_table(
        "sync_roles",
        sa.Column("organization_id", sa.Uuid(), primary_key=True),
        sa.Column("snapshot_id", sa.Uuid(), primary_key=True),
        sa.Column("id", sa.String(255), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("client_id", sa.String(255)),
        snapshot_fk(),
        ref("clients", "client_id"),
    )
    op.create_table(
        "sync_memberships",
        sa.Column("organization_id", sa.Uuid(), primary_key=True),
        sa.Column("snapshot_id", sa.Uuid(), primary_key=True),
        sa.Column("identity_id", sa.String(255), primary_key=True),
        sa.Column("group_id", sa.String(255), primary_key=True),
        ref("identities", "identity_id"),
        ref("groups", "group_id"),
    )
    op.create_table(
        "sync_group_roles",
        sa.Column("organization_id", sa.Uuid(), primary_key=True),
        sa.Column("snapshot_id", sa.Uuid(), primary_key=True),
        sa.Column("group_id", sa.String(255), primary_key=True),
        sa.Column("role_id", sa.String(255), primary_key=True),
        ref("groups", "group_id"),
        ref("roles", "role_id"),
    )
    op.create_table(
        "sync_composites",
        sa.Column("organization_id", sa.Uuid(), primary_key=True),
        sa.Column("snapshot_id", sa.Uuid(), primary_key=True),
        sa.Column("role_id", sa.String(255), primary_key=True),
        sa.Column("child_id", sa.String(255), primary_key=True),
        ref("roles", "role_id"),
        ref("roles", "child_id"),
    )
    op.create_table(
        "sync_identity_roles",
        sa.Column("organization_id", sa.Uuid(), primary_key=True),
        sa.Column("snapshot_id", sa.Uuid(), primary_key=True),
        sa.Column("identity_id", sa.String(255), primary_key=True),
        sa.Column("role_id", sa.String(255), primary_key=True),
        sa.Column("direct", sa.Boolean(), nullable=False),
        sa.Column("inherited", sa.Boolean(), nullable=False),
        ref("identities", "identity_id"),
        ref("roles", "role_id"),
    )


def downgrade():
    op.drop_table("sync_identity_roles")
    op.drop_table("sync_composites")
    op.drop_table("sync_group_roles")
    op.drop_table("sync_memberships")
    op.drop_table("sync_roles")
    op.drop_table("sync_groups")
    op.drop_table("sync_identities")
    op.drop_table("sync_clients")
    op.drop_table("identity_snapshots")
