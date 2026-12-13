"""Backend: serves the report and /api/rows.
Reads VW_Alex_QSM_Cost_vs_Budget from SQL Server (credentials in .env: DB_SERVER, DB_NAME,
DB_USER, DB_PASSWORD, optional DB_DRIVER); if that fails, falls back to the sqlite file.
Usage: .venv/bin/python server.py [--db PATH] [--port 8000]   (pip install -r requirements.txt)"""
import sqlite3, json, os, argparse, datetime, decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.join(HERE, 'db.sqlite')


def load_env():
    p = os.path.join(HERE, '.env')
    if os.path.exists(p):
        for line in open(p):
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"\''))


def norm(v):
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return float(v)
    return v


def fetch_sqlserver():
    try:
        import pyodbc
    except ImportError:
        raise RuntimeError('pyodbc is not installed (pip install -r requirements.txt)') from None
    e = os.environ
    conn = pyodbc.connect(
        f"DRIVER={{{e.get('DB_DRIVER', 'ODBC Driver 17 for SQL Server')}}};SERVER={e['DB_SERVER']};"
        f"DATABASE={e['DB_NAME']};UID={e['DB_USER']};PWD={e['DB_PASSWORD']};TrustServerCertificate=yes",
        timeout=5)
    try:
        cur = conn.execute('select * from dbo.VW_Alex_QSM_Cost_vs_Budget')
        cols = [d[0] for d in cur.description]
        return [{k: norm(v) for k, v in zip(cols, r)} for r in cur.fetchall()]
    finally:
        conn.close()


def fetch_sqlite(db):
    c = sqlite3.connect(f'file:{db}?mode=ro', uri=True); c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute('select * from results')]
    finally:
        c.close()


def load_rows(db):
    """Returns (rows, source); tries SQL Server first, then sqlite."""
    try:
        raw, source = fetch_sqlserver(), 'sqlserver'
    except Exception as e:
        print(f'SQL Server unavailable ({e}); using sqlite {db}', flush=True)
        raw, source = fetch_sqlite(db), 'sqlite'
    rows = []
    for r in raw:
        plain = r['ORD_REF'] is None  # account 600000007: invoice lines without order/items
        ordamt = (r['ORD_QNTY'] or 0) * (r['ORD_PRC_NE'] or 0)
        invamt = (r['INV_QNTY'] or 0) * (r['INV_PRC'] or 0)
        has_inv = r['INV_PRC'] is not None
        date = (r['ORD_DATE'] if not plain else r['INV_DATE']) or ''
        rows.append(dict(
            year=int(date[:4]) if date else None, date=date[:10], vessel=r['VSL_NAME'],
            account=r['Item_Account'].strip(), budget=r['BG_AMNT'],
            order=None if plain else r['ORD_REF'], supplier=r['ADR_NAME'],
            item=r['ITM_DESCR'] if not plain else r['INV_REF'], inv=r['INV_REF'] if not plain else None,
            curr=r['CURR'] or 'USD', plain=plain,
            ordqty=r['ORD_QNTY'], ordamt=None if plain else round(ordamt, 2),
            invqty=r['INV_QNTY'], invamt=round(invamt, 2) if has_inv else None,
            cost=round(invamt if has_inv else ordamt, 2)))
    return rows, source


class Handler(BaseHTTPRequestHandler):
    db = DEFAULT_DB

    def do_GET(self):
        path = self.path.split('?')[0]
        if path == '/api/rows':
            try:
                rows, source = load_rows(self.db)
                body, ctype, code, extra = json.dumps(rows).encode(), 'application/json', 200, source
            except Exception as e:
                body, ctype, code, extra = json.dumps({'error': str(e)}).encode(), 'application/json', 500, None
        elif path in ('/', '/index.html'):
            body, ctype, code, extra = open(os.path.join(HERE, 'template.html'), 'rb').read(), 'text/html; charset=utf-8', 200, None
        else:
            body, ctype, code, extra = b'not found', 'text/plain', 404, None
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        if extra:
            self.send_header('X-Data-Source', extra)
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=DEFAULT_DB)
    ap.add_argument('--port', type=int, default=8000)
    a = ap.parse_args()
    load_env()
    Handler.db = os.path.expanduser(a.db)
    try:
        fetch_sqlserver()
        src = 'SQL Server'
    except Exception as e:
        src = f'sqlite {Handler.db} (SQL Server unavailable: {e})'
    print(f'http://127.0.0.1:{a.port}/  (data source: {src})', flush=True)
    server = ThreadingHTTPServer(('127.0.0.1', a.port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nShutting down...')
    finally:
        server.server_close()
