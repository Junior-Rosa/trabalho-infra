import os, time, json
import redis
import pymysql
from flask import Flask, request, jsonify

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

def init_db():
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS matches (
                id INT AUTO_INCREMENT PRIMARY KEY,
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
    pipe = r.pipeline()
    for player, p in pts.items():
        pipe.zincrby('tournament:scores', p, player)
    pipe.execute()

    # Enfileira evento para o worker persistir no MySQL
    event = json.dumps({'player1': p1, 'player2': p2,
                        'winner': winner, 'pts': pts})
    r.rpush('match:events', event)

    return jsonify({'status': 'ok', 'points': pts})

@app.route('/ranking')
def ranking():
    top = r.zrevrange('tournament:scores', 0, -1, withscores=True)
    return jsonify([{'player': p, 'score': int(s)} for p, s in top])

@app.route('/health')
def health():
    return 'ok'

if __name__ == '__main__':
    time.sleep(5)
    init_db()
    app.run(host='0.0.0.0', port=5000)