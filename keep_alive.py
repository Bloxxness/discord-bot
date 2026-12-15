import os
from threading import Thread

from flask import Flask

app = Flask(__name__)


@app.route("/")
def home():
    return "I'm alive"


def keep_alive():
    port = int(os.getenv("PORT", "8000"))
    Thread(target=app.run, kwargs={"host": "0.0.0.0", "port": port}, daemon=True).start()
