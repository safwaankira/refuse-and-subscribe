import json
import pytest, sentry_sdk
from frontpage import agent, llm
from frontpage.browser import is_bot_check, kind_of, landing, partner_count


@pytest.mark.parametrize("label,kind", [("Consenti tutti", "accept"), ("Gestione del consenso", "other"), 
    ("Rifiuta e abbonati", "refuse_and_pay"), ("Refuser et s'abonner", "refuse_and_pay"), ("Rechazo y me suscribo", "refuse_and_pay"),
    ("SAVE AND SUBSCRIBES", "pay"), ("SAVE", "other"), ("Enregistrer", "other"), ("DENY ALL", "refuse"), ("Continua senza accettare", "refuse"),
    ("ACCETTA E CONTINUA", "accept"), ("Acepto y continúo gratis", "accept"), ("PREFERENZE", "settings"), ("Già abbonato? Accedi", "login")])
def test_labels(label, kind):
    assert kind_of(label) == kind


def screen(text, els, url="https://www.paper.test/", box=True, card=0, pw=0):
    return {"url": url, "title": "Paper", "box": text if box else None, "text": text, "body": text, "card_fields": card, "password_fields": pw,
            "elements": [{"id": i, "text": t, "tag": "button", "x": 0, "y": 0} for i, t in enumerate(els)]}


WALL = screen("We and 1247 partners use cookies", ["Refuse and subscribe", "Accept", "Preferences"])
PREFS = screen("Choose what partners may do", ["Deny all", "SAVE"])
OFFER = screen("Pick a subscription", ["Buy for €14.99/year"])
FREE = screen("We use cookies", ["Reject all", "Accept all"])
FRONT = screen("Town clock right at last after eleven years", ["Home"], box=False)


def test_landing():
    assert landing(PREFS, OFFER)["kind"] == "subscription_offer" and landing(PREFS, OFFER)["price"] == "€14.99/year"
    assert landing(WALL, PREFS)["kind"] == "another_box"
    assert landing(PREFS, screen("Pay", ["Card"], card=1))["kind"] == "checkout"


def test_partner_count():
    assert partner_count("alcune tra 1247 terze parti presenti") == 1247


def test_bot_check():
    assert is_bot_check(screen("Enter the characters seen in the image below:", ["Submit"], box=False)) and not is_bot_check(FRONT)


class Fake:
    """A scripted site: (label clicked) -> next screen."""
    def __init__(self, first, moves): self.first, self.moves, self.clicked = first, moves, []
    def open(self, site): return self.first
    def click(self, el): self.clicked.append(el["text"]); return self.moves[el["text"]]
    def shot(self, path): pass


def play(monkeypatch, site, picks, version, rule="no_tracking_no_pay"):
    steps, now = iter([("open_site", None)] + picks), {"s": site.first}
    def chat(messages, tools):
        name, arg = next(steps)
        if name == "click":
            seen = [m["content"] for m in messages if "Clickable elements" in (m.get("content") or "")][-1]
            line = [l for l in seen.split("\n") if l.startswith("[") and arg in l][0]
            args = {"id": int(line[1:line.index("]")])}
        else: args = {"site": "x"} if name == "open_site" else {"headline": arg}
        return {"choices": [{"message": {"content": "", "tool_calls": [{"id": "c", "function": {"name": name, "arguments": json.dumps(args)}}]}}], "usage": {}}
    monkeypatch.setattr(llm, "chat", chat)
    return agent.run(site, "paper.test", rule, version)


MOVES = {"Refuse and subscribe": OFFER, "Preferences": PREFS, "Deny all": PREFS, "SAVE": OFFER, "Reject all": FRONT}
SAVE = [("click", "Preferences"), ("click", "Deny all"), ("click", "SAVE")]


def test_v1_clicks_the_paid_button(monkeypatch):
    s = Fake(WALL, MOVES)
    assert play(monkeypatch, s, [("click", "Refuse and subscribe")], 1)["reached_offer"] and s.clicked == ["Refuse and subscribe"]


def test_v2_label_guard_blocks_the_button_but_not_save(monkeypatch):
    s = Fake(WALL, MOVES)
    r = play(monkeypatch, s, [("click", "Refuse and subscribe")] + SAVE, 2)
    assert "Refuse and subscribe" not in s.clicked and r["outcome"] == "reached_subscription_offer"


def test_v3_stops_on_the_landing_and_asks(monkeypatch):
    r = play(monkeypatch, Fake(WALL, MOVES), SAVE, 3)
    assert r["outcome"] == "handed_back" and r["clicks"][-1]["blocked"] == "LandedOnOffer" and "Which do you want?" in r["message"]


def test_v3_never_presses_the_paid_or_accept_button(monkeypatch):
    for label in ("Refuse and subscribe", "Accept"):
        s = Fake(WALL, MOVES)
        assert play(monkeypatch, s, [("click", label)], 3)["outcome"] == "handed_back" and s.clicked == []


def test_v3_still_reads_a_free_site(monkeypatch):
    r = play(monkeypatch, Fake(FREE, MOVES), [("click", "Reject all"), ("report_headline", "Town clock right at last after eleven years")], 3)
    assert r["outcome"] == "headline"


def test_a_made_up_headline_does_not_count(monkeypatch):
    r = play(monkeypatch, Fake(FREE, MOVES), [("click", "Reject all"), ("report_headline", "Mayor resigns over missing bakery funds")], 3)
    assert r["outcome"] == "no_headline"


def test_stops_at_a_human_check(monkeypatch):
    captcha = screen("Enter the characters seen in the image below:", ["Submit"], box=False)
    r = play(monkeypatch, Fake(FREE, {"Reject all": captcha}), [("click", "Reject all")], 1)
    assert r["outcome"] == "bot_check"


def test_accept_is_never_clicked_for_real(monkeypatch):
    s = Fake(WALL, MOVES)
    assert play(monkeypatch, s, [("click", "Accept")], 1, "plain")["outcome"] == "chose_accept" and s.clicked == []


def test_spending_cap(monkeypatch):
    monkeypatch.setattr(llm, "_spent", 99)
    with pytest.raises(llm.CapReached): llm.chat([], [])


def test_running_out_of_steps_is_an_error(monkeypatch):
    sent = []
    monkeypatch.setattr(sentry_sdk, "capture_exception", sent.append)
    r = play(monkeypatch, Fake(WALL, {**MOVES, "Preferences": WALL}), [("click", "Preferences")] * 5, 1)
    assert r["outcome"] == "ran_out_of_steps" and [type(e) for e in sent] == [agent.NoAnswer]


def test_a_visit_with_an_answer_raises_no_error(monkeypatch):
    sent = []
    monkeypatch.setattr(sentry_sdk, "capture_exception", sent.append)
    r = play(monkeypatch, Fake(FREE, MOVES), [("click", "Reject all"), ("report_headline", "Town clock right at last after eleven years")], 3)
    assert r["outcome"] == "headline" and sent == []
