import fakeredis
import pytest

import app as app_module


@pytest.fixture
def client():
    app_module.r = fakeredis.FakeStrictRedis(decode_responses=True)
    app_module.app.config['TESTING'] = True
    return app_module.app.test_client()


def test_health(client):
    resp = client.get('/health')
    assert resp.status_code == 200
    assert resp.data == b'ok'


def test_metrics_exposes_prometheus_format(client):
    resp = client.get('/metrics')
    assert resp.status_code == 200
    assert b'api_http_requests_total' in resp.data


def test_register_match_requires_players(client):
    resp = client.post('/match', json={'player1': 'ana'})
    assert resp.status_code == 400


def test_register_match_winner_gets_3_points(client):
    resp = client.post('/match', json={'player1': 'ana', 'player2': 'bia', 'winner': 'ana'})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body['points'] == {'ana': 3, 'bia': 0}

    ranking = client.get('/ranking').get_json()
    scores = {r['player']: r['score'] for r in ranking}
    assert scores['ana'] == 3
    assert scores['bia'] == 0


def test_register_match_draw_gives_1_point_each(client):
    resp = client.post('/match', json={'player1': 'ana', 'player2': 'bia'})
    body = resp.get_json()
    assert body['points'] == {'ana': 1, 'bia': 1}


def test_register_match_enqueues_event_for_worker(client):
    client.post('/match', json={'player1': 'ana', 'player2': 'bia', 'winner': 'ana'})
    assert app_module.r.llen('match:events') == 1
