"""`routine` não pode ser chave de `reviewQueues` (2 Dez 2026).

No core, os principais das rotinas são `routine:<id>` e os dos gatilhos das filas `<fila>:<gatilho>`:
um gatilho `x` numa fila `routine` teria o mesmo principal que a rotina `x`, e a paragem de emergência
desativava os dois (contrato 364).
"""
import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import ClientProfileSchema, RESERVED_QUEUE_KEYS


def test_fila_routine_recusada():
    with pytest.raises(ValidationError) as e:
        ClientProfileSchema.model_validate({"reviewQueues": {"routine": {}}})
    assert "reservado" in str(e.value)


def test_outras_filas_aceites():
    p = ClientProfileSchema.model_validate({"reviewQueues": {"pedidos": {}, "routines": {}, "Routine": {}}})
    assert set(p.reviewQueues) == {"pedidos", "routines", "Routine"}


def test_lista_reservada():
    assert RESERVED_QUEUE_KEYS == frozenset({"routine"})
