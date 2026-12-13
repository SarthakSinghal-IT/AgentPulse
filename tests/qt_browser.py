"""Optional offscreen browser runner. Use only with a trusted tests.browser artifact."""
import csv
import json
import os
from pathlib import Path
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtCore import QTimer, QUrl

app = QApplication(["AgentPulse regression"])
view = QWebEngineView()
view.resize(int(sys.argv[2]), int(sys.argv[3]))
view.show()
requests = []
with tempfile.TemporaryDirectory() as folder:
    def save(request):
        requests.append(request)
        request.setDownloadDirectory(folder)
        request.accept()

    view.page().profile().downloadRequested.connect(save)
    url = QUrl(sys.argv[1])
    assert url.isLocalFile()
    url.setQuery("native=1")
    view.setUrl(url)

    def poll():
        if view.title().startswith(("PASS", "FAIL")):
            app.quit()
        else:
            QTimer.singleShot(100, poll)

    QTimer.singleShot(20000, app.quit)
    QTimer.singleShot(250, poll)
    app.exec()
    assert view.title() == 'PASS', view.title()
    files = {p.suffix: p for p in Path(folder).iterdir()}
    assert {'.md','.csv','.json'} <= files.keys(), files.keys()
    trace = json.loads(files['.json'].read_text())
    tid = trace['workflow']['id']
    assert tid in files['.md'].read_text() and 'output' in files['.md'].read_text()
    assert next(csv.DictReader(files['.csv'].read_text().splitlines()))['retry_id'] == tid
    print('PASS', view.width(), view.height(), 'DOM and three saved exports')
