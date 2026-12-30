"""Automated tests for SJCE Ride."""

# The ordinary fixture suite must never write to an operator's configured
# database. Only LivePostgresTests explicitly opts in via TEST_DATABASE_URL.
import os

os.environ["DATABASE_URL"] = ""
os.environ["SUPABASE_DB_URL"] = ""
os.environ["SMTP_HOST"] = ""
os.environ["RIDE_OFFICE_EMAIL"] = ""
os.environ["RIDE_TRIAL"] = ""
