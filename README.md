# Alert Deduplication Engine

Motor de deduplicacao e supressao de alertas, o tipo de componente que
fica entre um sistema de monitoramento (ex: Prometheus) e o canal de
notificacao (ex: PagerDuty, Slack), para evitar que um operador seja
inundado por notificacoes repetidas do mesmo problema.

## Funcionalidades

- `process_alert(fingerprint, status)`: processa uma atualizacao de
  alerta e retorna a decisao: `notify` (deve notificar), `suppress_duplicate`
  (mesmo status de antes, ja notificado) ou `suppress_flapping` (alerta
  instavel, mudo temporariamente).
- Deduplicacao: repeticoes do mesmo status para o mesmo alerta nao geram
  nova notificacao; apenas mudancas de status (ex: firing -> resolved)
  notificam de novo.
- Deteccao de flapping: um alerta que alterna de estado rapido demais
  (mais que `flap_threshold` vezes dentro de `flap_window_seconds`) fica
  mudo por `mute_duration_seconds`, pois alternancia tao rapida costuma
  ser ruido, nao um evento acionavel.
- `is_muted(fingerprint)`: consulta se um alerta esta atualmente mudo.

## Problema resolvido

Sistemas de monitoramento frequentemente reavaliam regras de alerta em
intervalos curtos (ex: a cada 15s) e reenviariam uma notificacao a cada
avaliacao enquanto a condicao persistir, inundando o operador com
dezenas de notificacoes identicas para o mesmo problema. Alem disso,
uma metrica proxima de um limiar pode oscilar rapidamente entre
"firing" e "resolved" (flapping), gerando uma notificacao a cada
oscilacao — pior que nao notificar, pois acostuma o operador a ignorar
alertas. Este motor resolve os dois problemas: notifica apenas em
mudancas reais de estado, e detecta e silencia automaticamente alertas
que estao oscilando rapido demais para serem uteis.

## Arquitetura

- `src/alert_dedup/engine.py` — `AlertDeduplicationEngine`: mantem,
  por fingerprint, o ultimo status conhecido e uma fila (`deque`) com os
  instantes das transicoes recentes, usada para contar transicoes dentro
  da janela de flap.

## Instalacao

```powershell
pip install -r requirements.txt
```

## Uso

```python
from alert_dedup.engine import AlertDeduplicationEngine, AlertDecision

engine = AlertDeduplicationEngine(flap_threshold=4, flap_window_seconds=300)

decisao = engine.process_alert(fingerprint="cpu-alta:host=web-01", status="firing")
if decisao == AlertDecision.NOTIFY:
    enviar_notificacao(...)
```

## Testes

```powershell
pytest -v
```

10 testes cobrindo notificacao na primeira ocorrencia, supressao de
duplicata no mesmo status, notificacao em mudanca real de status,
rastreamento independente por fingerprint, deteccao e mudo por
flapping, persistencia do mudo durante sua duracao, destravamento apos
o mudo expirar e exclusao de transicoes fora da janela de flap.

## Limitacoes conhecidas

- Estado mantido em memoria de processo unico; uma implantacao com
  multiplas instancias do motor precisaria de um armazenamento
  compartilhado (ex: Redis) para deduplicar corretamente entre elas.
- Nao implementa agrupamento de alertas relacionados em um unico
  incidente (ex: multiplos alertas do mesmo host durante uma queda),
  apenas deduplicacao e supressao por fingerprint individual.

## Licenca

MIT
