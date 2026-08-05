from buildservice.orchestrator import authorize, route_topic


def test_topics_route_to_narrow_skills():
    assert route_topic("ПТО") == "pto-document-review"
    assert route_topic("Договоры") == "contract-review"
    assert route_topic("Неизвестная тема") == "dispatcher"


def test_external_actions_require_confirmation():
    decision = authorize("send_email")
    assert decision.allowed is True
    assert decision.confirmation_required is True


def test_high_risk_actions_are_denied_and_stop_wins():
    assert authorize("initiate_payment").allowed is False
    assert authorize("analyze_internal_document", stopped=True).allowed is False

