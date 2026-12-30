"""``python -m invoice``: the console script's other spelling."""

from .app import app

if __name__ == "__main__":
    app.run()
