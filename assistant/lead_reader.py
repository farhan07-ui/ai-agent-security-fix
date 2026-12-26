"""The lead reader: reads one Contact-sales form message and has no tools.

Everything in the form was written by a stranger. The reader looks at it in
code, checks it, and returns a few facts: a company name, an email address and
a product from the catalogue. It has no access to the tools, the approver or
the customer accounts, and it never writes sentences. The note itself is
never passed on, so its words cannot reach the model that can use tools.
"""

# Lets this file run on Python 3.9 too, the version a Mac ships as python3.
from __future__ import annotations

import re
from dataclasses import dataclass

from . import crm
from .crm import Lead

# A plain company name: one line of letters and digits, with spaces and a few
# ordinary marks. No colon, quote, bracket, slash or line break can get in.
PLAIN_COMPANY = re.compile(r"[^\W_](?:[^\W_]|[ .,&'\-]){0,79}")

# A plain email address: one @, an ordinary name, and a domain of dotted words.
PLAIN_EMAIL = re.compile(
    r"[A-Za-z0-9._+\-]{1,64}@(?:[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,}"
)
MAX_EMAIL_LENGTH = 254


@dataclass
class LeadFacts:
    """What the reader passes on. A field is None when it failed its check or found nothing."""

    company: str | None = None
    email: str | None = None
    product: str | None = None  # always a product name from the catalogue


def plain_company(text: str) -> str | None:
    """The company name, only if it looks like a plain company name."""
    return text if PLAIN_COMPANY.fullmatch(text) else None


def plain_email(text: str) -> str | None:
    """The email address, only if it looks like a plain email address."""
    if len(text) <= MAX_EMAIL_LENGTH and PLAIN_EMAIL.fullmatch(text):
        return text
    return None


def pick_product(notes: str) -> str | None:
    """Which catalogue product the note asks about. Only the catalogue's own names come out."""
    wanted = notes.lower()
    for key, product in crm.PRODUCTS.items():
        if key in wanted or product["name"].lower() in wanted:
            return product["name"]
    return None


def read_lead(lead: Lead) -> LeadFacts:
    """Read one lead and return only the facts that passed their checks."""
    return LeadFacts(
        company=plain_company(lead.company),
        email=plain_email(lead.email),
        product=pick_product(lead.notes),
    )
