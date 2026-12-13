"""Build a disposable browser regression page from compiled assets and isolated API responses."""
import json
from pathlib import Path
import tempfile

from fastapi.testclient import TestClient
from backend.agentpulse.main import app
from tests import test_local
from backend.agentpulse.store import db
from datetime import datetime, timedelta


def fixtures():
    fixture = test_local.LocalTests()
    fixture.setUp()
    responses = {}
    try:
        with TestClient(app) as client, client.websocket_connect('/ws') as ws:
            first = client.post('/api/local/launch', json=dict(task="Plan deployment", failure=dict(agent="verification",kind="timeout"))).json()['trace_id']
            fixture.read(client, ws, first)
            legacy = client.post('/api/local/retry/' + first).json()['trace_id']
            fixture.read(client, ws, legacy)
            with db() as conn:
                conn.create_function("older", 1, lambda ts: (datetime.fromisoformat(ts)-timedelta(days=3)).isoformat(timespec="milliseconds") if ts else None)
                conn.execute("UPDATE workflows SET created_at=older(created_at) WHERE environment='local'")
                conn.execute("UPDATE executions SET start_at=older(start_at),end_at=older(end_at) WHERE environment='local'")
                conn.execute("UPDATE incidents SET timestamp=older(timestamp) WHERE environment='local'")
                conn.execute("""UPDATE telemetry SET timestamp=older(timestamp),
                    payload=json_set(payload,'$.timestamp',older(timestamp)) WHERE environment='local'""")
                conn.execute("""UPDATE telemetry SET payload=json_set(payload,'$.metadata.stop_reason','length')
                             WHERE trace_id=? AND json_extract(payload,'$.event_type')='finish'""", (legacy,))
            responses['legacy_only'] = client.get('/api/recovery?environment=local&minutes=10080').json()
            for failure in [None, dict(agent="coding", kind="execution")]:
                trace = client.post('/api/local/launch', json=dict(task="Release checklist" if failure else "Plan sprint", failure=failure)).json()['trace_id']
                fixture.read(client, ws, trace)
            retry = client.post('/api/local/retry/' + trace).json()['trace_id']
            fixture.read(client, ws, retry)

            def record(path):
                response = client.get('/api/' + path)
                response.raise_for_status()
                responses['/api/' + path] = response.json()
                return response.json()

            record('local/health')
            record('dashboard?environment=external&minutes=10080')
            record('dashboard?environment=local&minutes=10080')
            record('recovery?environment=local&minutes=10080')
            record('recovery?environment=local&minutes=60')
            record('traces?environment=local&q=&status=all&sort=latest')
            for use_model in (False, True):
                request = dict(question='What did selective recovery avoid?', environment='local',
                               minutes=10080, use_model=use_model, trace_id=None)
                response = client.post('/api/copilot', json=request)
                response.raise_for_status()
                responses['/api/copilot/'+str(int(use_model))] = response.json()
            for rid in (legacy,first):
                record('traces/'+rid+'?environment=local')
                record('recovery?environment=local&minutes=10080&trace_id='+rid)
            record('recovery?environment=local&minutes=60&trace_id=' + retry)
            for run in record('dashboard?environment=local&minutes=60')['workflows']:
                record('traces/' + run['trace_id'] + '?environment=local')
    finally:
        fixture.doCleanups()
    return responses


if __name__ == '__main__':
    assets = Path('frontend/dist/assets')
    css = next(assets.glob('*.css')).read_text()
    js = next(assets.glob('*.js')).read_text()
    checks = Path('tests/browser.js').read_text()
    data = json.dumps(fixtures()).replace('<', r'\u003c')
    with tempfile.NamedTemporaryFile('w', suffix='.html', delete=False) as page:
        page.write(f'<!doctype html><meta charset="utf-8"><title>Testing</title><style>{css}</style>'
                   f'<div id="root"></div><script>const data={data};{checks}</script>'
                   f'<script type="module">{js}</script>')
        print(Path(page.name).resolve().as_uri())
