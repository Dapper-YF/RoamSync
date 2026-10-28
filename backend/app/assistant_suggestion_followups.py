"""Bind an optional follow-up to its own suggestion, never another list item.

This is a subject-presence boundary, not semantic entailment or geographical
verification. It has no tools, persistence, writer permissions or city catalogue.
"""
import re
import unicodedata


def _subject_key(value):
    return "".join(char for char in unicodedata.normalize("NFKC",value).casefold() if char.isalnum())


def bound_suggestion_followup(title, question="", suggestion_type="place"):
    title=title.strip()
    question=question.strip()
    subject=title
    # Experience/strategy labels may carry examples after a colon. Those
    # examples need not be repeated in every valid natural follow-up. A place
    # identity remains the complete title; a parent venue is not its alias.
    if suggestion_type in {"experience","strategy"}:
        subject=re.split(r"[:：]",title,maxsplit=1)[0].strip() or title
    key=_subject_key(subject)
    if question and key and key in _subject_key(question):
        return question
    # Discard the mismatched optional sentence as one unit. Prefixing the old
    # question with the right name would still ask about the wrong subject.
    if suggestion_type=="strategy":
        return f"关于{title}，请结合刚才的问题说说具体怎么做。"
    if suggestion_type=="experience":
        return f"聊聊{title}：有哪些具体内容值得了解？"
    return f"我想进一步了解{title}，有哪些值得比较的体验和需要核实的条件？"
