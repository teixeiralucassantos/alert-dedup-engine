from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Deque, Dict


class AlertDecision:
    NOTIFY = "notify"
    SUPPRESS_DUPLICATE = "suppress_duplicate"
    SUPPRESS_FLAPPING = "suppress_flapping"


@dataclass
class _AlertState:
    status: str = None
    last_notified_at: float = None
    transition_times: Deque[float] = field(default_factory=deque)
    muted_until: float = None


class AlertDeduplicationEngine:
    """Motor de deduplicacao e supressao de alertas, o tipo de componente
    que fica entre um sistema de monitoramento (ex: Prometheus) e o canal
    de notificacao (ex: PagerDuty, Slack), para evitar que um operador
    seja inundado por notificacoes repetidas do MESMO problema.

    Cada alerta e identificado por uma "fingerprint" (ex: hash de
    nome-da-regra + rotulos). O motor aplica duas protecoes:

    1. Deduplicacao: se o mesmo alerta continuar disparando (status
       "firing") sem mudar de estado, apenas a primeira ocorrencia gera
       notificacao; repeticoes dentro do mesmo estado sao suprimidas ate
       que o alerta mude de status (ex: para "resolved") e dispare de
       novo depois.
    2. Deteccao de flapping: se um alerta alternar entre "firing" e
       "resolved" mais que `flap_threshold` vezes dentro de
       `flap_window_seconds`, ele e considerado instavel ("flapping") e
       fica mudo (nenhuma notificacao, nem de volta a normalidade) por
       `mute_duration_seconds`, pois uma alternancia tao rapida tende a
       ser ruido, nao um evento acionavel.
    """

    def __init__(
        self,
        flap_threshold: int = 4,
        flap_window_seconds: float = 300.0,
        mute_duration_seconds: float = 900.0,
        clock: Callable[[], float] = None,
    ):
        self._flap_threshold = flap_threshold
        self._flap_window_seconds = flap_window_seconds
        self._mute_duration_seconds = mute_duration_seconds
        self._clock = clock or (lambda: 0.0)
        self._states: Dict[str, _AlertState] = {}

    def _get_state(self, fingerprint: str) -> _AlertState:
        if fingerprint not in self._states:
            self._states[fingerprint] = _AlertState()
        return self._states[fingerprint]

    def _prune_old_transitions(self, state: _AlertState, now: float) -> None:
        while state.transition_times and now - state.transition_times[0] > self._flap_window_seconds:
            state.transition_times.popleft()

    def process_alert(self, fingerprint: str, status: str) -> str:
        now = self._clock()
        state = self._get_state(fingerprint)

        if state.muted_until is not None:
            if now < state.muted_until:
                state.status = status
                return AlertDecision.SUPPRESS_FLAPPING
            state.muted_until = None  # mudo expirou

        status_changed = state.status != status

        if status_changed and state.status is not None:
            state.transition_times.append(now)
            self._prune_old_transitions(state, now)
            if len(state.transition_times) >= self._flap_threshold:
                state.muted_until = now + self._mute_duration_seconds
                state.status = status
                return AlertDecision.SUPPRESS_FLAPPING

        state.status = status

        if not status_changed:
            return AlertDecision.SUPPRESS_DUPLICATE

        state.last_notified_at = now
        return AlertDecision.NOTIFY

    def is_muted(self, fingerprint: str) -> bool:
        state = self._states.get(fingerprint)
        if state is None or state.muted_until is None:
            return False
        return self._clock() < state.muted_until
