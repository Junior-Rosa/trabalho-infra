import os, time, json
import redis
import psycopg2
from flask import Flask, request, jsonify, Response
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

app = Flask(__name__)

r = redis.Redis(
    host=os.environ.get('REDIS_HOST', 'redis'),
    port=6379, decode_responses=True
)

# ── Métricas Prometheus ──────────────────────────────────────────
HTTP_REQUESTS = Counter(
    'api_http_requests_total', 'Total de requisições HTTP recebidas',
    ['method', 'endpoint', 'status']
)
HTTP_LATENCY = Histogram(
    'api_http_request_duration_seconds', 'Latência das requisições HTTP',
    ['endpoint']
)
MATCHES_TOTAL = Counter(
    'api_matches_registered_total', 'Total de partidas registradas'
)
REDIS_ERRORS = Counter(
    'api_redis_errors_total', 'Total de erros de comunicação com Redis'
)
QUEUE_LENGTH = Gauge(
    'api_match_events_queue_length', 'Tamanho atual da fila match:events no Redis'
)


def get_db():
    return psycopg2.connect(
        host=os.environ.get('DB_HOST', 'postgres'),
        port=os.environ.get('DB_PORT', '5432'),
        user=os.environ.get('POSTGRES_USER', 'torneio'),
        password=os.environ.get('POSTGRES_PASSWORD', 'torneio123'),
        dbname=os.environ.get('POSTGRES_DB', 'torneio')
    )


def init_db():
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS matches (
                id SERIAL PRIMARY KEY,
                player1 VARCHAR(50) NOT NULL,
                player2 VARCHAR(50) NOT NULL,
                winner  VARCHAR(50),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS players (
                name    VARCHAR(50) PRIMARY KEY,
                points  INT DEFAULT 0,
                wins    INT DEFAULT 0,
                losses  INT DEFAULT 0,
                draws   INT DEFAULT 0
            )
        """)
    conn.commit(); conn.close()


@app.before_request
def _start_timer():
    request._t0 = time.time()


@app.after_request
def _record_metrics(response):
    endpoint = request.path
    HTTP_REQUESTS.labels(request.method, endpoint, response.status_code).inc()
    if hasattr(request, '_t0'):
        HTTP_LATENCY.labels(endpoint).observe(time.time() - request._t0)
    return response


@app.route('/match', methods=['POST'])
def register_match():
    data = request.get_json()
    p1 = data.get('player1', '')
    p2 = data.get('player2', '')
    winner = data.get('winner')  # None = empate

    if not p1 or not p2:
        return jsonify({'error': 'player1 e player2 obrigatórios'}), 400

    # Calcula pontos: vitória=3, empate=1, derrota=0
    if winner == p1:
        pts = {p1: 3, p2: 0}
    elif winner == p2:
        pts = {p1: 0, p2: 3}
    else:
        pts = {p1: 1, p2: 1}

    # Atualiza Redis Sorted Set atomicamente
    try:
        pipe = r.pipeline()
        for player, p in pts.items():
            pipe.zincrby('tournament:scores', p, player)
        pipe.execute()

        # Enfileira evento para o worker persistir no Postgres
        event = json.dumps({'player1': p1, 'player2': p2,
                            'winner': winner, 'pts': pts})
        r.rpush('match:events', event)
        QUEUE_LENGTH.set(r.llen('match:events'))
    except redis.RedisError:
        REDIS_ERRORS.inc()
        return jsonify({'error': 'falha ao acessar redis'}), 503

    MATCHES_TOTAL.inc()
    return jsonify({'status': 'ok', 'points': pts})


@app.route('/ranking')
def ranking():
    try:
        top = r.zrevrange('tournament:scores', 0, -1, withscores=True)
    except redis.RedisError:
        REDIS_ERRORS.inc()
        return jsonify({'error': 'falha ao acessar redis'}), 503
    return jsonify([{'player': p, 'score': int(s)} for p, s in top])


@app.route('/health')
def health():
    return 'ok'


@app.route('/metrics')
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


if __name__ == '__main__':
    time.sleep(5)
    init_db()
    app.run(host='0.0.0.0', port=5000)
