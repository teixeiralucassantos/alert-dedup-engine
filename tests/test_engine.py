from alert_dedup.engine import AlertDeduplicationEngine, AlertDecision


def make_clock(start=0.0):
    state = {"now": start}

    def clock():
        return state["now"]

    def advance(seconds):
        state["now"] += seconds

    return clock, advance


def test_first_firing_alert_notifies():
    engine = AlertDeduplicationEngine()
    decision = engine.process_alert("alerta-cpu-alta", "firing")
    assert decision == AlertDecision.NOTIFY


def test_repeated_firing_without_status_change_is_suppressed_as_duplicate():
    engine = AlertDeduplicationEngine()
    engine.process_alert("alerta-cpu-alta", "firing")
    decision = engine.process_alert("alerta-cpu-alta", "firing")
    assert decision == AlertDecision.SUPPRESS_DUPLICATE


def test_status_change_to_resolved_notifies_again():
    engine = AlertDeduplicationEngine()
    engine.process_alert("alerta-cpu-alta", "firing")
    decision = engine.process_alert("alerta-cpu-alta", "resolved")
    assert decision == AlertDecision.NOTIFY


def test_firing_again_after_resolved_notifies():
    engine = AlertDeduplicationEngine()
    engine.process_alert("alerta-cpu-alta", "firing")
    engine.process_alert("alerta-cpu-alta", "resolved")
    decision = engine.process_alert("alerta-cpu-alta", "firing")
    assert decision == AlertDecision.NOTIFY


def test_different_alerts_are_tracked_independently():
    engine = AlertDeduplicationEngine()
    engine.process_alert("alerta-a", "firing")
    decision = engine.process_alert("alerta-b", "firing")
    assert decision == AlertDecision.NOTIFY  # alerta novo, nao e duplicata do alerta-a


def test_flapping_alert_gets_muted_after_threshold_transitions():
    clock, advance = make_clock()
    engine = AlertDeduplicationEngine(flap_threshold=3, flap_window_seconds=300, clock=clock)

    engine.process_alert("alerta-instavel", "firing")
    advance(10)
    engine.process_alert("alerta-instavel", "resolved")
    advance(10)
    engine.process_alert("alerta-instavel", "firing")
    advance(10)
    decision = engine.process_alert("alerta-instavel", "resolved")  # 3a transicao dentro da janela

    assert decision == AlertDecision.SUPPRESS_FLAPPING
    assert engine.is_muted("alerta-instavel")


def test_muted_alert_stays_suppressed_until_mute_expires():
    clock, advance = make_clock()
    engine = AlertDeduplicationEngine(
        flap_threshold=2, flap_window_seconds=300, mute_duration_seconds=100, clock=clock
    )

    engine.process_alert("alerta-instavel", "firing")
    advance(5)
    engine.process_alert("alerta-instavel", "resolved")  # 1a transicao
    advance(5)
    decision = engine.process_alert("alerta-instavel", "firing")  # 2a transicao -> muta
    assert decision == AlertDecision.SUPPRESS_FLAPPING

    advance(50)
    decision = engine.process_alert("alerta-instavel", "resolved")  # ainda dentro do mudo
    assert decision == AlertDecision.SUPPRESS_FLAPPING


def test_alert_unmutes_after_mute_duration_expires():
    clock, advance = make_clock()
    # janela de flap curta para que as transicoes antigas expirem junto com o mudo,
    # evitando que o alerta seja remutado imediatamente ao destravar
    engine = AlertDeduplicationEngine(
        flap_threshold=2, flap_window_seconds=20, mute_duration_seconds=100, clock=clock
    )

    engine.process_alert("alerta-instavel", "firing")
    advance(5)
    engine.process_alert("alerta-instavel", "resolved")  # 1a transicao
    advance(5)
    engine.process_alert("alerta-instavel", "firing")  # 2a transicao -> muta

    advance(101)  # mudo expirou
    decision = engine.process_alert("alerta-instavel", "resolved")
    assert decision == AlertDecision.NOTIFY


def test_transitions_outside_flap_window_do_not_count_toward_threshold():
    clock, advance = make_clock()
    engine = AlertDeduplicationEngine(flap_threshold=2, flap_window_seconds=50, clock=clock)

    engine.process_alert("alerta-lento", "firing")
    advance(60)  # fora da janela de flap
    decision = engine.process_alert("alerta-lento", "resolved")
    assert decision == AlertDecision.NOTIFY  # so uma transicao dentro da janela, nao flapping


def test_is_muted_returns_false_for_unknown_alert():
    engine = AlertDeduplicationEngine()
    assert engine.is_muted("nunca-visto") is False
