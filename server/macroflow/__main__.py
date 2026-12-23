"""python -m macroflow : démarre le serveur local et ouvre le navigateur."""
import argparse, threading, webbrowser


def main():
    a = argparse.ArgumentParser(prog="macroflow", description="MACROFLOW, terminal local de simulation (0 EUR)")
    a.add_argument("--port", type=int, default=8230)
    a.add_argument("--no-browser", action="store_true")
    a.add_argument("--reset-demo", action="store_true", help="efface l'état de la démo, conserve imports et réglages")
    o = a.parse_args()
    from .engine.factory import VAR
    if o.reset_demo:
        for f in VAR.glob("demo.sqlite*"):
            f.unlink()
        print("Démo réinitialisée.")
        return
    import uvicorn
    from .api.app import create_app
    url = f"http://127.0.0.1:{o.port}"
    print(f"MACROFLOW : {url}  (Ctrl+C pour arrêter)")
    if not o.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    app = create_app()
    threading.Thread(target=app.state.hub.rt, args=("demo",), daemon=True).start()      # préparation pendant l'ouverture du navigateur
    uvicorn.run(app, host="127.0.0.1", port=o.port, log_level="warning", ws_max_size=1 << 20)


if __name__ == "__main__":
    main()
