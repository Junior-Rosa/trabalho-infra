import os, time, json, threading
import redis
import psycopg2
from flask import Flask, Response
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

app = Flask(__name__)

r = redis.Redis(
    host=os.environ.get('REDIS_HOST', 'redis'),
    port=6379, decode_responses=True
)

# ── Métricas Prometheus ──────────────────────────────────────────
EVENTS_PROCESSED = Counter(
    'worker_events_processed_total', 'Total de eventos de partida persistidos no Postgres'
)
EVENTS_FAILED = Counter(
    'worker_events_failed_total', 'Total de eventos que falharam ao persistir'
)
PROCESS_LATENCY = Histogram(
    'worker_event_processing_seconds', 'Tempo para processar e persistir um evento'
)
QUEUE_LENGTH = Gauge(
    'worker_match_events_queue_length', 'Tamanho atual da fila match:events no Redis'
)


def get_db():
    return psycopg2.connect(
        host=os.environ.get('DB_HOST', 'postgres'),
        port=os.environ.get('DB_PORT', '5432'),
        user=os.environ.get('POSTGRES_USER', 'torneio'),
        password=os.environ.get('POSTGRES_PASSWORD', 'torneio123'),
        dbname=os.environ.get('POSTGRES_DB', 'torneio')
    )


def persist_event(cur, data):
    cur.execute(
        "INSERT INTO matches (player1, player2, winner) VALUES (%s,%s,%s)",
        (data['player1'], data['player2'], data.get('winner'))
    )
    for player, pts in data['pts'].items():
        cur.execute("""
            INSERT INTO players (name, points) VALUES (%s, %s)
            ON CONFLICT (name) DO UPDATE SET points = players.points + EXCLUDED.points
        """, (player, pts))


def consume_loop():
    print('Worker iniciado — aguardando partidas...')
    while True:
        try:
            QUEUE_LENGTH.set(r.llen('match:events'))
            item = r.blpop('match:events', timeout=5)
            if not item:
                continue
            t0 = time.time()
            data = json.loads(item[1])
            conn = get_db()
            with conn.cursor() as cur:
                persist_event(cur, data)
            conn.commit(); conn.close()
            EVENTS_PROCESSED.inc()
            PROCESS_LATENCY.observe(time.time() - t0)
        except Exception as e:
            print(f'Erro worker: {e}')
            EVENTS_FAILED.inc()
            time.sleep(2)


@app.route('/sse/ranking')
def sse_ranking():
    def generate():
        while True:
            top = r.zrevrange('tournament:scores', 0, 9, withscores=True)
            payload = json.dumps([{'player': p, 'score': int(s)} for p, s in top])
            yield f"data: {payload}\n\n"
            time.sleep(3)
    return Response(generate(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache',
                             'X-Accel-Buffering': 'no'})


@app.route('/health')
def health():
    return 'ok'


@app.route('/metrics')
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


if __name__ == '__main__':
    time.sleep(6)
    t = threading.Thread(target=consume_loop, daemon=True)
    t.start()
    app.run(host='0.0.0.0', port=5001)
