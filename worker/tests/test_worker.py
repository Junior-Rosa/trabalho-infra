from unittest.mock import MagicMock

import fakeredis
import pytest

import worker as worker_module


@pytest.fixture
def client():
    worker_module.r = fakeredis.FakeStrictRedis(decode_responses=True)
    worker_module.app.config['TESTING'] = True
    return worker_module.app.test_client()


def test_health(client):
    resp = client.get('/health')
    assert resp.status_code == 200
    assert resp.data == b'ok'


def test_metrics_exposes_prometheus_format(client):
    resp = client.get('/metrics')
    assert resp.status_code == 200
    assert b'worker_events_processed_total' in resp.data


def test_persist_event_inserts_match_and_upserts_points():
    cur = MagicMock()
    data = {'player1': 'ana', 'player2': 'bia', 'winner': 'ana',
            'pts': {'ana': 3, 'bia': 0}}

    worker_module.persist_event(cur, data)

    insert_call = cur.execute.call_args_list[0]
    assert 'INSERT INTO matches' in insert_call.args[0]
    assert insert_call.args[1] == ('ana', 'bia', 'ana')

    upsert_calls = cur.execute.call_args_list[1:]
    assert len(upsert_calls) == 2
    for call in upsert_calls:
        assert 'ON CONFLICT (name)' in call.args[0]
