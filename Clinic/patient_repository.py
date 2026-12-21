# -*- coding: utf-8 -*-
"""
Read-only access to the Airtable "Patients" table.

This module intentionally exposes NO create, update or delete operations.
Patient records are managed directly in Airtable; the kiosk only reads them.
"""

import os
from pathlib import Path

try:
    from pyairtable import Api
except Exception:
    Api = None

try:
    from dotenv import load_dotenv
except Exception:
    load_dotenv = None

try:
    import config
except Exception:
    config = None


TABLE_NAME = "Patients"

# Maximum number of rows shown in a name-search results list.
MAX_SEARCH_RESULTS = 50


class PatientLookupError(Exception):
    """Raised when a lookup cannot be completed or is ambiguous."""


def _load_env():
    if load_dotenv is None:
        return

    here = Path(__file__).resolve().parent
    candidates = [
        Path.cwd() / ".env",
        here / ".env",
        here.parent / ".env",
        here.parent / "medication_sys" / ".env",
        here.parent / "Clinic" / ".env",
    ]

    for env_path in candidates:
        try:
            if env_path.exists():
                load_dotenv(str(env_path), override=False)
        except Exception:
            pass


def get_airtable_settings():
    _load_env()

    token = getattr(config, "AIRTABLE_TOKEN", None) if config else None
    base_id = getattr(config, "BASE_ID", None) if config else None

    token = token or os.getenv("AIRTABLE_TOKEN") or os.getenv("AIRTABLE_API_KEY")
    base_id = base_id or os.getenv("BASE_ID") or os.getenv("AIRTABLE_BASE_ID")

    return token, base_id


def escape_formula_text(value):
    """Escape a value for use inside a single-quoted Airtable formula string."""
    return str(value or "").replace("\\", "\\\\").replace("'", "\\'")


def clean_value(value):
    """
    Convert an Airtable field value to display text:
    ['Russian'] -> 'Russian', lists joined with ', ', dicts (collaborators,
    linked values) -> their name/text.
    """
    if value is None:
        return ""
    if isinstance(value, dict):
        for key in ("name", "text", "value", "email", "url"):
            if value.get(key):
                return str(value[key]).strip()
        return ""
    if isinstance(value, (list, tuple)):
        parts = [clean_value(item) for item in value]
        return ", ".join(part for part in parts if part)
    text = str(value).strip()
    return "" if text.lower() in ("none", "null", "nan") else text


class PatientRepository:
    """Read-only wrapper around the Airtable Patients table."""

    def __init__(self):
        self.table = None
        self.error = ""
        self._connect()

    def _connect(self):
        if Api is None:
            self.error = "pyairtable is not installed."
            return

        token, base_id = get_airtable_settings()
        if not token or not base_id:
            self.error = "Airtable settings are missing or not loaded."
            return

        try:
            self.table = Api(token).table(base_id, TABLE_NAME)
        except Exception as error:
            print(f"PatientRepository: connection failed: {error}")
            self.error = "Could not connect to Airtable."
            self.table = None

    @property
    def is_ready(self):
        return self.table is not None

    def _require_table(self):
        if self.table is None:
            raise PatientLookupError(self.error or "Airtable is not available.")

    def list_all(self):
        """
        Every patient record, sorted by name (read-only). Used to pre-load the
        Find Patient list, which is then filtered locally as the user types.
        """
        self._require_table()
        try:
            return self.table.all(sort=["Name"])
        except Exception as error:
            print(f"PatientRepository: list failed: {error}")
            raise PatientLookupError("Could not load patients from Airtable. Check the connection.")

    def search_by_name(self, text):
        """
        Partial, case-insensitive name search.

        Also includes a record whose Personal ID exactly equals the text, so
        staff can type an ID when no scanner is available. Returns a list of
        Airtable record dicts sorted by name (at most MAX_SEARCH_RESULTS), and
        a flag that is True when more matches exist than were returned.
        """
        self._require_table()

        query = str(text or "").strip()
        if not query:
            raise PatientLookupError("Please enter a name to search.")

        escaped = escape_formula_text(query)
        formula = (
            "OR("
            f"FIND(LOWER('{escaped}'), LOWER({{Name}} & '')) > 0,"
            f"TRIM({{Personal ID}} & '') = '{escaped}'"
            ")"
        )

        try:
            records = self.table.all(
                formula=formula,
                sort=["Name"],
                max_records=MAX_SEARCH_RESULTS + 1,
            )
        except Exception as error:
            print(f"PatientRepository: name search failed: {error}")
            raise PatientLookupError("Could not search Airtable. Check the connection.")

        truncated = len(records) > MAX_SEARCH_RESULTS
        return records[:MAX_SEARCH_RESULTS], truncated

    def find_by_personal_id(self, personal_id):
        """
        Exact Personal ID lookup used for scanned cards.

        Returns the single matching record. Raises PatientLookupError when no
        record or more than one record matches - it never guesses.
        """
        self._require_table()

        value = str(personal_id or "").strip()
        if not value:
            raise PatientLookupError("The scanned card is empty.")

        escaped = escape_formula_text(value)
        formula = f"TRIM({{Personal ID}} & '') = '{escaped}'"

        try:
            records = self.table.all(formula=formula, max_records=2)
        except Exception as error:
            print(f"PatientRepository: ID lookup failed: {error}")
            raise PatientLookupError("Could not search Airtable. Check the connection.")

        if not records:
            raise PatientLookupError(f"No patient found with Personal ID '{value}'.")

        if len(records) > 1:
            raise PatientLookupError(
                f"More than one patient has Personal ID '{value}'. "
                "Please resolve the duplicate in Airtable."
            )

        return records[0]

    def find_by_exact_name(self, full_name):
        """
        Exact (case-insensitive, trimmed) full-name lookup used by Check-In.

        Returns the single matching record. Raises PatientLookupError when no
        record or more than one record matches - it never guesses.
        """
        self._require_table()

        value = str(full_name or "").strip()
        if not value:
            raise PatientLookupError("Please enter your full name.")

        escaped = escape_formula_text(value)
        formula = f"LOWER(TRIM({{Name}} & '')) = LOWER(TRIM('{escaped}'))"

        try:
            records = self.table.all(formula=formula, max_records=2)
        except Exception as error:
            print(f"PatientRepository: name lookup failed: {error}")
            raise PatientLookupError("Could not search Airtable. Check the connection.")

        if not records:
            raise PatientLookupError(f"No patient found with the name '{value}'.")

        if len(records) > 1:
            raise PatientLookupError(
                f"More than one patient is named '{value}'. "
                "Please use your Personal ID instead."
            )

        return records[0]
