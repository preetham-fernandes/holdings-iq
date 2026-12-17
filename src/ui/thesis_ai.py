"""The two Gemini features on the Thesis page (CONTRACT section 13).

1. "Suggest rules from text" in the thesis form: Gemini proposes rules from the thesis
   text, Python checks them, and the kept ones are added to the rules table (not saved:
   the user checks them and presses Save thesis).
2. "Explain with AI" on the Rule check tab of a thesis that needs review: three short
   parts (what changed, why it matters, what to look at next) from facts worked out in
   Python, including the past years and the company's events and filings.
"""
import streamlit as st

from src.analysis.event_calcs import today_utc
from src.analysis.rule_history import history_lines, history_table
from src.llm.client import BUSY, forget_failure, gemini_key_present, last_failure
from src.llm.explain_breach import event_lines, explain_breach, news_lines
from src.ui.news_tab import company_news_for, industry_news_for
from src.llm.thesis_to_rules import thesis_to_rules
from src.ui import events_panel
from src.validation.thesis_rules import format_rule

SUGGEST_KEY = "ai_suggestion"        # {form suffix: {"rules": [...], "version": n}}
MESSAGE_KEY = "ai_suggestion_message"
EXPLAIN_KEY = "ai_explanations"      # {(ticker, version, as_of): text or None}
AI_ICON = ":material/auto_awesome:"

NO_KEY = ("AI suggestions need a Gemini API key. Add GEMINI_API_KEY to the .env file. "
          "You can still add rules by hand.")
NO_TEXT = "Write your thesis first, then Gemini can suggest rules from it."
FAILED = ("Couldn't reach Gemini right now. Your text is safe. Try again in a minute, or "
          "add rules by hand.")
BUSY_MESSAGE = "Gemini is busy right now. Try again in a minute."
NOTHING = ("No numbers for the six metrics were found in your text, so nothing was added. "
           "Write numbers as digits, like \"revenue growth above 5%\".")


# --- suggest rules ------------------------------------------------------------------

def merge_rules(existing, proposed):
    """(rules for the table, rules added, number already in the table). Existing rows
    keep their order; new ones go at the end; exact duplicates are not added."""
    have = {(r["metric"], r["operator"], r["value"]) for r in existing}
    added = [r for r in proposed if (r["metric"], r["operator"], r["value"]) not in have]
    return existing + added, added, len(proposed) - len(added)


def dropped_message(item):
    """(kind, text) for one rule that was not added. A number written as a word is
    something the user can fix, so it is a warning with the next step."""
    rule, detail = item["rule"], item.get("detail")
    if item.get("kind") == "words":
        digit = rule.split()[-1].rstrip("%x")
        return ("warning", f'{rule} wasn\'t added because "{detail}" is written as a word. '
                           f"Write it as a digit ({digit}) and press Suggest rules from text "
                           "again, or add the rule to the table yourself.")
    if item.get("kind") == "not_written":
        return ("caption", f"{rule} wasn't added: {rule.split()[-1]} isn't in your text.")
    if item.get("kind") == "unsupported" and detail:
        return ("caption", f"{detail[0].upper()}{detail[1:]} can't be checked yet, so it "
                           "wasn't added.")
    return ("caption", f"Not added: {rule} ({item['reason']}).")


def suggestion_messages(result, existing_count):
    """(kind, text) messages for the result of thesis_to_rules after merging."""
    merged, added, duplicates = merge_rules(result["existing"], result["rules"])
    messages = []
    if added:
        first, last = existing_count + 1, existing_count + len(added)
        rows = f"row {first}" if first == last else f"rows {first} to {last}"
        rule_word = "rule" if len(added) == 1 else "rules"
        messages.append(("success", f"Added {len(added)} {rule_word} from your text, {rows}: "
                         + "; ".join(format_rule(r) for r in added)
                         + f". Check {'it' if len(added) == 1 else 'them'}, then press Save "
                           "thesis."))
    for note in result.get("notes") or []:
        messages.append(("info", note + " Change it in the table if you meant something "
                                        "else."))
    dropped = [dropped_message(item) for item in result["dropped"]]
    messages += [m for m in dropped if m[0] == "warning"]     # the ones to act on first
    if duplicates:
        messages.append(("caption", f"{duplicates} suggested rule"
                         f"{' was' if duplicates == 1 else 's were'} already in the table."))
    messages += [m for m in dropped if m[0] != "warning"]
    if result["ignored"]:
        quotes = "; ".join(f'"{i}"' for i in result["ignored"])
        they = "it has" if len(result["ignored"]) == 1 else "they have"
        messages.append(("caption", f"Kept in your text but not checked, because {they} no "
                                    f"number for one of the six metrics: {quotes}"))
    if not added and not duplicates:
        messages.insert(0, ("info", NOTHING))
    return merged, messages


def suggest(suffix, text, ticker, existing):
    """Ask Gemini for rules, keep the merged table for the next run, and the messages."""
    if not (text or "").strip():
        messages, merged = [("info", NO_TEXT)], None
    elif not gemini_key_present():
        messages, merged = [("warning", NO_KEY)], None
    else:
        with st.spinner("Gemini is reading your thesis..."):
            forget_failure()
            result = thesis_to_rules(text, ticker or "a US-listed stock")
        if result is None:
            busy = last_failure() == BUSY
            text = f"{BUSY_MESSAGE} Your text is safe." if busy else FAILED
            messages, merged = [("warning" if busy else "error", text)], None
        else:
            merged, messages = suggestion_messages({**result, "existing": existing},
                                                   len(existing))
    store = st.session_state.setdefault(SUGGEST_KEY, {})
    if merged is not None:
        version = store.get(suffix, {}).get("version", 0) + 1
        store[suffix] = {"rules": merged, "version": version}
    st.session_state[MESSAGE_KEY] = {"suffix": suffix, "messages": messages}


def editor_seed(suffix, saved_rules):
    """(rules to show in the editor, editor key version). After a suggestion the editor is
    rebuilt with the merged rules under a new key."""
    seed = st.session_state.get(SUGGEST_KEY, {}).get(suffix)
    return (seed["rules"], seed["version"]) if seed else (saved_rules, 0)


def forget(suffix):
    """After a save, the table shows the saved rules again."""
    st.session_state.get(SUGGEST_KEY, {}).pop(suffix, None)


def render_messages(suffix):
    shown = st.session_state.get(MESSAGE_KEY)
    if not shown or shown["suffix"] != suffix:
        return
    st.session_state.pop(MESSAGE_KEY)
    for kind, text in shown["messages"]:
        getattr(st, kind)(text)


# --- explain a breach ---------------------------------------------------------------

SECTIONS = (("what_changed", "What changed"),
            ("why_it_matters", "Why it matters for your thesis"),
            ("look_next", "What to look at next"))
NEWS_NOTE = ("Recent company and industry headlines are part of the facts when they are "
             "available. A sentiment word is a reading of a headline, not a fact about the "
             "company.")
NOT_SHOWN = ("The explanation used numbers that are not in your figures, so it was not "
             "shown. Press Explain with AI to try again.")
NOT_REACHED = "Couldn't reach Gemini right now. Try again in a minute."


def explain_facts(record, result, today):
    """(past years lines, events lines, news lines) for explain_breach, worked out in Python."""
    table, data = result
    history = history_lines(history_table(table, data))
    ticker = record["ticker"]
    events = event_lines(events_panel.events_for("actions", ticker),
                         events_panel.events_for("filings", ticker), today)
    news = news_lines(company_news_for(ticker), industry_news_for(ticker))
    return history, events, news


def _plain(text):
    """Gemini's sentence as plain text in st.markdown ("$" would start a formula)."""
    return text.replace("$", "\\$")


def render_explain(record, result):
    """Under the past years of a thesis that needs review. One Gemini call per thesis
    version and data date; the answer is kept for the session."""
    table, data = result
    cache = st.session_state.setdefault(EXPLAIN_KEY, {})
    key = (record["ticker"], record["version"], (data or {}).get("as_of"))
    if key not in cache:
        if not st.button("Explain with AI", icon=AI_ICON,
                         help="Explains why the broken rules matter for your thesis, using "
                              "your figures, past years, events and filings."):
            return
        if not gemini_key_present():
            st.warning("Explanations need a Gemini API key. Add GEMINI_API_KEY to the .env "
                       "file.")
            return
        with st.spinner("Gemini is writing an explanation..."):
            history, events, news = explain_facts(record, result, today_utc())
            forget_failure()
            cache[key] = explain_breach(record, table, (data or {}).get("fiscal_year_end"),
                                        history, events, news)
    parts = cache[key]
    if parts is None:
        reason = last_failure()   # None: Gemini answered, but the answer was not usable
        st.warning(BUSY_MESSAGE if reason == BUSY else NOT_REACHED if reason else NOT_SHOWN)
        cache.pop(key, None)
        return
    with st.container(border=True):
        st.markdown(f"**Why {record['ticker']} needs review**")
        for name, title in SECTIONS:
            st.markdown(f"**{title}**  \n{_plain(parts[name])}")
        st.caption(NEWS_NOTE)
