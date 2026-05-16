"""Add risk_score to compliance_cases, add index on created_at

Revision ID: 002
Revises: 001
Create Date: 2025-04-08 14:20:00.000000

Note: risk_score column was in the initial schema (001) but the index on created_at
was missed. Also adding the client_id+status compound index for list queries
which were slow in production with >5000 cases.
"""
from alembic import op
import sqlalchemy as sa

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade():
    # The risk_score column already exists from migration 001.
    # This migration was created when we noticed it was missing from the ORM
    # definition — turns out it was in both all along. Keeping this migration
    # as a no-op for the column, but using it to add the missing indexes.

    op.create_index(
        "ix_compliance_cases_created_at",
        "compliance_cases",
        ["created_at"],
    )
    op.create_index(
        "ix_compliance_cases_client_status",
        "compliance_cases",
        ["client_id", "status"],
    )
    op.create_index(
        "ix_transaction_screening_screened_at",
        "transaction_screening_results",
        ["screened_at"],
    )


def downgrade():
    op.drop_index("ix_compliance_cases_created_at", "compliance_cases")
    op.drop_index("ix_compliance_cases_client_status", "compliance_cases")
    op.drop_index("ix_transaction_screening_screened_at", "transaction_screening_results")
