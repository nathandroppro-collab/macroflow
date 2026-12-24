"""python -m macroflow : démarre le serveur local et ouvre le navigateur."""
import argparse, json, os, socket, sys, threading, time, urllib.request, webbrowser


def alive(port, me):
    """Vrai si le MACROFLOW du processus `me` répond sur ce port. Le proxy du système est ignoré : l'appel reste sur le poste."""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/health", timeout=3) as r:
            h = json.load(r)
            return h.get("name") == "MACROFLOW" and h.get("pid", me) == me          # une autre copie peut occuper ce port
    except (OSError, ValueError):
        return False


def free(port):
    with socket.socket() as s:
        if os.name != "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def running(pid):
    """Port de l'instance déjà ouverte sur ce dossier de données, sinon None."""
    try:
        me, port = map(int, pid.read_text("utf-8").split()[:2])
    except (OSError, ValueError):
        return None
    return port if alive(port, me) else None


def main():
    a = argparse.ArgumentParser(prog="macroflow", description="MACROFLOW, terminal local de simulation (0 EUR)")
    a.add_argument("--port", type=int, default=8230, help="port local, 8230 par défaut")
    a.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    a.add_argument("--stop", action="store_true", help="arrête l'instance en cours")
    a.add_argument("--reset-demo", action="store_true", help="efface l'état de la démo, conserve imports et réglages")
    o = a.parse_args()
    from .engine.factory import VAR
    pid = VAR / "macroflow.pid"
    port = running(pid)
    if o.stop:
        if port is None:
            print("MACROFLOW ne tourne pas.")
            return 0
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(f"http://127.0.0.1:{port}/shutdown", method="POST"), timeout=5).close()
        for _ in range(150):
            if not pid.exists():
                print("MACROFLOW est arrêté.")
                return 0
            time.sleep(.1)
        print("MACROFLOW ne s'est pas arrêté : fermez sa fenêtre.")
        return 1
    if o.reset_demo:
        if port is not None:
            print("Arrêtez d'abord MACROFLOW : Ctrl+C dans sa fenêtre, ou l'option --stop.")
            return 1
        for f in VAR.glob("demo.sqlite*"):
            f.unlink()
        print("Démo réinitialisée.")
        return 0
    if port is not None:                           # deux serveurs sur les mêmes fichiers se contrediraient
        print(f"MACROFLOW tourne déjà : http://127.0.0.1:{port}")
        if not o.no_browser:
            webbrowser.open(f"http://127.0.0.1:{port}")
        return 0
    port = next((p for p in range(o.port, o.port + 20) if free(p)), None)
    if port is None:
        print(f"Aucun port libre entre {o.port} et {o.port + 19}. Choisissez-en un autre avec --port.")
        return 1
    if port != o.port:
        print(f"Le port {o.port} est occupé par un autre programme : MACROFLOW utilise le {port}.")
    import uvicorn
    from .api.app import create_app
    url = f"http://127.0.0.1:{port}"
    app = create_app()
    threading.Thread(target=app.state.hub.rt, args=("demo",), daemon=True).start()      # préparation pendant l'ouverture du navigateur
    srv = app.state.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", ws_max_size=1 << 20, timeout_graceful_shutdown=3))

    def ready():
        while not srv.started and not srv.should_exit:
            time.sleep(.05)
        if srv.started:
            print(f"MACROFLOW : {url}  (Ctrl+C pour arrêter)", flush=True)
            if not o.no_browser:
                webbrowser.open(url)
    threading.Thread(target=ready, daemon=True).start()
    pid.parent.mkdir(parents=True, exist_ok=True)
    pid.write_text(f"{os.getpid()} {port}", "utf-8")
    try:
        srv.run()
    except KeyboardInterrupt:                      # Ctrl+C : l'arrêt propre a déjà eu lieu
        pass
    finally:
        pid.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
