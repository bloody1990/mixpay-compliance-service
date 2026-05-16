"""Initial schema: compliance_cases and transaction_screening_results

Revision ID: 001
Revises:
Create Date: 2025-03-12 09:14:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "compliance_cases",
        sa.Column("id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("client_id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("case_type", sa.Enum("kyb", "kyc", "aml", "enhanced_dd", name="casetype"), nullable=False),
        sa.Column("status", sa.Enum("pending", "in_review", "approved", "rejected", "escalated", "closed", name="casestatus"), nullable=False, server_default="pending"),
        sa.Column("risk_score", sa.Float(), nullable=True),
        sa.Column("risk_level", sa.Enum("low", "medium", "high", "critical", name="risklevel"), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("reviewer_id", sa.String(128), nullable=True),
        sa.Column("external_ref", sa.String(256), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_compliance_cases_client_id", "compliance_cases", ["client_id"])
    op.create_index("ix_compliance_cases_status", "compliance_cases", ["status"])

    op.create_table(
        "transaction_screening_results",
        sa.Column("id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("transfer_id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("client_id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("risk_level", sa.Enum("low", "medium", "high", "critical", name="risklevel"), nullable=False),
        sa.Column("flags", sa.JSON(), nullable=False),
        sa.Column("case_id", mssql.UNIQUEIDENTIFIER(), sa.ForeignKey("compliance_cases.id"), nullable=True),
        sa.Column("screened_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_transaction_screening_transfer_id", "transaction_screening_results", ["transfer_id"])
    op.create_index("ix_transaction_screening_client_id", "transaction_screening_results", ["client_id"])


def downgrade():
    op.drop_table("transaction_screening_results")
    op.drop_table("compliance_cases")
