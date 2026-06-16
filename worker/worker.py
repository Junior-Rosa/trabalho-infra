import os, time, json, threading
import redis
import pymysql
from flask import Flask, Response

app = Flask(__name__)

r = redis.Redis(
    host=os.environ.get('REDIS_HOST', 'redis'),
    port=6379, decode_responses=True
)

def get_db():
    return pymysql.connect(
        host=os.environ.get('DB_HOST', 'db'),
        user=os.environ.get('MYSQL_USER', 'torneio'),
        password=os.environ.get('MYSQL_PASSWORD', 'torneio123'),
        database=os.environ.get('MYSQL_DATABASE', 'torneio'),
        cursorclass=pymysql.cursors.DictCursor
    )

def consume_loop():
    print('Worker iniciado — aguardando partidas...')
    while True:
        try:
            item = r.blpop('match:events', timeout=5)
            if not item:
                continue
            data = json.loads(item[1])
            conn = get_db()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO matches (player1, player2, winner) VALUES (%s,%s,%s)",
                    (data['player1'], data['player2'], data.get('winner'))
                )
                for player, pts in data['pts'].items():
                    cur.execute("""
                        INSERT INTO players (name, points) VALUES (%s, %s)
                        ON DUPLICATE KEY UPDATE points = points + VALUES(points)
                    """, (player, pts))
            conn.commit(); conn.close()
        except Exception as e:
            print(f'Erro worker: {e}')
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

if __name__ == '__main__':
    time.sleep(6)
    t = threading.Thread(target=consume_loop, daemon=True)
    t.start()
    app.run(host='0.0.0.0', port=5001)