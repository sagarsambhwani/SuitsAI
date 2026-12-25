"""Frozen passage pairs. No bank text in git. Whitespace and PDF line wraps normalized."""
from hashlib import sha256
from pathlib import Path
import re

from pypdf import PdfReader

FILES = {
    "1005.pdf": "91ba4ba89719aeb5d425967e16c0949246d510eb0537a2582f3bd4c85beaebf3",
    "1026.pdf": "cc26939d0123cc27b8afe3cb1c3f756d1fb6cf3efdfe7a7c8dbb09cd425935e6",
    "chase.pdf": "ede8b13d3b84d29b28c4a31997203a3f3e957c8f5039303f0b7330bb57f68c95",
    "bofa.pdf": "d8c647a994855dc1620596bc37661aa836b1512a815909944a828ef7b00b2186",
}


def page(name, number):
    path = Path("downloads", name)
    if sha256(path.read_bytes()).hexdigest() != FILES[name]:
        raise ValueError(name)
    text = PdfReader(path).pages[number-1].extract_text()
    return " ".join(re.sub(r" *- *\n", "", text).split())


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i) + len(end)]


def cases():
    e = page("1005.pdf", 2)
    z = page("1026.pdf", 2)
    c = page("chase.pdf", 14)
    b = page("bofa.pdf", 1)
    extension = between(e, "The applicable time is 20", "was made.")
    new = between(c, "If your first account deposit", "extended to 20 business days.")
    ack = between(z, "The creditor shall mail", "within the 30-day period;")
    letter = between(b, "Within 30 days of receiving", "received your letter.")
    resolution = between(z, "The creditor shall comply", "after receiving a billing error notice.")
    reply = between(b, "Within 90 days", "bill is correct.")
    check = between(page("1005.pdf", 1), "shall determine whether", "notice of error.")
    investigate = between(c, "We will determine whether", "any error promptly.")
    return [
        ("ordinary", check, investigate, "consistent"),
        ("notice", ack, letter, "unknown"),
        ("extension", extension, new, "unknown"),
        ("cycles", resolution, reply, "unknown"),
        ("slower", check, investigate.replace("10 business", "14 business"), "conflict"),
        ("faster", check, investigate.replace("10 business", "7 business"), "consistent"),
        ("waiver", ack, letter + " No acknowledgment is sent for unresolved disputes under $75.", "conflict"),
        ("longer", extension, new.replace("20 business", "35 business"), "conflict"),
        ("late", resolution, reply.replace("90 days", "120 days"), "conflict"),
        ("different", extension, letter, "unknown"),
    ]
