#!/usr/bin/env python3
"""
ENNE ESSE AUTO · MOTOREXPO BRESCIA — Programma di Installazione Guidata Dashboard
Permette al concessionario di:
1. Scegliere con una finestra grafica la cartella dove installare la Dashboard.
2. Creare la cartella "Dashboard Enne Esse Auto" con SOLO la Dashboard e la Cartella Foto Auto.
3. Collegare automaticamente la sincronizzazione Cloud H24 (GitHub) e creare l'icona sul Desktop.
4. Avviare il server (server_foto.py) e aprire subito la Dashboard nel browser.
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

_DIR_STRUMENTI = str(Path(__file__).resolve().parent)
if _DIR_STRUMENTI not in sys.path:
    sys.path.insert(0, _DIR_STRUMENTI)

from http_sicuro import verifica_token_github

REPO_GITHUB_URL = "https://github.com/Ennesseauto/enneesseauto-vetrina.git"
CLOUD_PAGES_URL = "https://Ennesseauto.github.io/enneesseauto-vetrina"
PORTA = 8765
CREATE_NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0


def scegli_cartella_destinazione() -> Path | None:
    if len(sys.argv) > 1 and sys.argv[1].strip():
        return Path(sys.argv[1].strip())

    desktop = Path.home() / "Desktop"
    iniziale = str(desktop if desktop.exists() else Path.home())

    # Tentativo 1: Tkinter nativo di Python
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        messagebox.showinfo(
            "Installazione Dashboard — Enne Esse Auto",
            "Benvenuto nell'installazione della Dashboard Parco Auto di Enne Esse Auto.\n\n"
            "Nella prossima finestra scegli la cartella del PC (ad esempio il Desktop o Documenti) "
            "dove vuoi avere a disposizione la cartella della Dashboard.",
            parent=root,
        )
        scelta = filedialog.askdirectory(
            title="Scegli dove posizionare la cartella 'Dashboard Enne Esse Auto'",
            initialdir=iniziale,
            mustexist=True,
            parent=root,
        )
        root.destroy()
        if scelta:
            return Path(scelta)
        return None
    except Exception:
        pass

    # Tentativo 2: Fallback finestra nativa Windows via PowerShell
    ps_script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$f = New-Object System.Windows.Forms.FolderBrowserDialog; "
        "$f.Description = 'Scegli dove posizionare la cartella Dashboard Enne Esse Auto'; "
        f"$f.SelectedPath = '{iniziale}'; "
        "if ($f.ShowDialog() -eq 'OK') { Write-Output $f.SelectedPath }"
    )
    r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps_script], capture_output=True, text=True)
    out = (r.stdout or "").strip()
    return Path(out) if out else None


def mostra_messaggio_finale(titolo: str, testo: str):
    if "--no-gui" in sys.argv:
        print(f"\n{titolo}\n{testo}\n")
        return
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        messagebox.showinfo(titolo, testo, parent=root)
        root.destroy()
    except Exception:
        print(f"\n{titolo}\n{testo}\n")


def crea_collegamento_windows(percorso_lnk: Path, target_path: Path, working_dir: Path, descrizione: str):
    ps = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{percorso_lnk}'); "
        f"$s.TargetPath = '{target_path}'; "
        f"$s.WorkingDirectory = '{working_dir}'; "
        f"$s.Description = '{descrizione}'; "
        "$s.Save()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)


def server_attivo() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORTA}/api/stato", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    print("=================================================================")
    print("  INSTALLAZIONE DASHBOARD PARCO AUTO — ENNE ESSE AUTO")
    print("=================================================================\n")

    # Assicura che Pillow sia presente per la conversione WebP delle foto extra
    try:
        import PIL  # noqa: F401
    except ImportError:
        print("Installazione componente grafico Pillow in corso...")
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "pillow"], capture_output=True)

    cartella_sorgente_repost = Path(__file__).resolve().parent.parent
    print("In attesa della selezione della cartella di installazione...")
    cartella_padre = scegli_cartella_destinazione()
    if not cartella_padre:
        print("Installazione annullata dall'utente.")
        sys.exit(0)

    if cartella_padre.name.lower() == "dashboard enne esse auto":
        dest_root = cartella_padre
    else:
        dest_root = cartella_padre / "Dashboard Enne Esse Auto"

    dest_repost = dest_root / "repost"
    dest_foto = dest_root / "Cartella Foto Auto"

    print(f"\n1. Creazione cartella Dashboard in:\n   {dest_root}")
    dest_root.mkdir(parents=True, exist_ok=True)
    dest_repost.mkdir(parents=True, exist_ok=True)
    dest_foto.mkdir(parents=True, exist_ok=True)

    # 2. Copia SOLO i file della Dashboard
    elementi_da_copiare = [
        "gestione-foto.html",
        "Manuale Operativo Concessionario.md",
        "assets",
        "dati",
        "embed",
        "strumenti",
    ]
    for nome in elementi_da_copiare:
        src = cartella_sorgente_repost / nome
        dst = dest_repost / nome
        if not src.exists():
            continue
        if src.is_dir():
            if dst.exists():
                shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.tmp"))
        else:
            shutil.copy2(src, dst)

    man_src = cartella_sorgente_repost / "Manuale Operativo Concessionario.md"
    if man_src.exists():
        shutil.copy2(man_src, dest_root / "Manuale Operativo Concessionario.md")

    # 3. Scrive configurazione.json puntando a "../Cartella Foto Auto" e al Cloud H24
    config = {
        "concessionario_slug": "enne-esse-auto-motorexpo-brescia",
        "cartella_drive": "../Cartella Foto Auto",
        "contatti_propri": {
            "telefono": "+39 030 0985415",
            "whatsapp": "+39 348 9379494",
        },
        "controlli_prima_di_rimuovere": 2,
        "soglia_allarme_sparizione": 0.4,
        "qualita_webp": 84,
        "accesso_rete_locale": True,
        "porta_dashboard": PORTA,
        "cloud_url": CLOUD_PAGES_URL,
    }
    (dest_repost / "configurazione.json").write_text(
        json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    # 4. Scrive lo script VBS di avvio del server (server_foto.py, NON aggiorna_annunci.py!)
    py_exe = sys.executable
    vbs_server = dest_repost / "strumenti" / "avvia_server_silenzioso.vbs"
    vbs_server.write_text(
        "' Avvia il server locale della Dashboard (server_foto.py) in background senza finestra nera\r\n"
        'Set fso = CreateObject("Scripting.FileSystemObject")\r\n'
        'Set shell = CreateObject("WScript.Shell")\r\n'
        "cartellaStrumenti = fso.GetParentFolderName(WScript.ScriptFullName)\r\n"
        "cartellaRepost = fso.GetParentFolderName(cartellaStrumenti)\r\n"
        'fileLog = cartellaRepost & "\\dati\\server_foto.log"\r\n'
        f'pyExe = "{py_exe}"\r\n'
        'comando = "cmd /c cd /d """ & cartellaRepost & """ && set PYTHONIOENCODING=utf-8 && (""" & pyExe & """ ""strumenti\\server_foto.py"" --no-browser > """ & fileLog & """ 2>&1 || python ""strumenti\\server_foto.py"" --no-browser >> """ & fileLog & """ 2>&1 || py -3 ""strumenti\\server_foto.py"" --no-browser >> """ & fileLog & """ 2>&1)"\r\n'
        "shell.Run comando, 0, False\r\n",
        encoding="utf-8",
    )

    bat_avvia = dest_root / "Avvia Dashboard.bat"
    bat_avvia.write_text(
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        "title Dashboard Parco Auto - Enne Esse Auto\r\n"
        'cd /d "%~dp0repost"\r\n'
        "curl.exe -s -o nul http://127.0.0.1:8765/api/stato\r\n"
        "if %ERRORLEVEL% EQU 0 (\r\n"
        '    start "" "http://127.0.0.1:8765/repost/gestione-foto.html"\r\n'
        "    exit /b 0\r\n"
        ")\r\n"
        'wscript.exe "%~dp0repost\\strumenti\\avvia_server_silenzioso.vbs"\r\n'
        "timeout /t 2 /nobreak >nul\r\n"
        'start "" "http://127.0.0.1:8765/repost/gestione-foto.html"\r\n',
        encoding="utf-8",
    )

    # 5. Collega automaticamente il repository Git / Token API HTTPS per la sincronizzazione Cloud H24
    print("2. Configurazione sincronizzazione Cloud H24 (GitHub)...")
    file_auth_dest = dest_repost / "strumenti" / ".gh_auth.json"
    if not file_auth_dest.exists() and "--no-gui" not in sys.argv:
        try:
            import tkinter as tk
            from tkinter import messagebox, simpledialog

            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            while True:
                tok = simpledialog.askstring(
                    "Collegamento Cloud H24 (GitHub)",
                    "Incolla qui il Token di accesso GitHub (inizia con ghp_... o github_pat_...)\n"
                    "ATTENZIONE: non inserire la password dell'account GitHub, ma il codice ghp_...:",
                    parent=root,
                )
                if not tok or not tok.strip():
                    break
                tok_pulito = tok.strip()
                ok_tok, msg_tok = verifica_token_github(tok_pulito, user_agent="EnneEsseAuto-Setup", timeout=10)
                if ok_tok:
                    file_auth_dest.write_text(json.dumps({"token": tok_pulito}, indent=2) + "\n", encoding="utf-8")
                    break
                if not messagebox.askretrycancel(
                    "Verifica Token GitHub",
                    f"{msg_tok}\n\nVuoi riprovare?",
                    parent=root,
                ):
                    break
            root.destroy()
        except Exception:
            pass

    gitignore = dest_root / ".gitignore"
    gitignore.write_text(
        "Cartella Foto Auto/\nrepost/foto-drive/\n__pycache__/\n*.py[cod]\n*.tmp\n",
        encoding="utf-8",
    )
    try:
        if not (dest_root / ".git").exists():
            subprocess.run(["git", "init", "-b", "main"], cwd=str(dest_root), capture_output=True, timeout=10)
        subprocess.run(["git", "config", "user.name", "Dashboard Enne Esse Auto"], cwd=str(dest_root), capture_output=True, timeout=5)
        subprocess.run(["git", "config", "user.email", "dashboard@enneesseauto.local"], cwd=str(dest_root), capture_output=True, timeout=5)
        subprocess.run(["git", "remote", "remove", "origin"], cwd=str(dest_root), capture_output=True, timeout=5)
        subprocess.run(["git", "remote", "add", "origin", REPO_GITHUB_URL], cwd=str(dest_root), capture_output=True, timeout=5)
        subprocess.run(["git", "fetch", "origin", "main"], cwd=str(dest_root), capture_output=True, timeout=20)
        subprocess.run(["git", "reset", "--mixed", "origin/main"], cwd=str(dest_root), capture_output=True, timeout=10)
    except Exception:
        pass

    # 6. Crea l'icona sul Desktop e l'avvio automatico di Windows
    print("3. Creazione collegamento sul Desktop e avvio automatico...")
    desktop = Path.home() / "Desktop"
    if desktop.exists():
        crea_collegamento_windows(
            desktop / "Dashboard Enne Esse Auto.lnk",
            bat_avvia,
            dest_root,
            "Apri la Dashboard Parco Auto di Enne Esse Auto",
        )

    startup_dir = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup"
    if startup_dir.exists() and vbs_server.exists():
        crea_collegamento_windows(
            startup_dir / "DashboardEnneEsseAuto_Server.lnk",
            vbs_server,
            dest_repost,
            "Server locale Dashboard Enne Esse Auto",
        )

    # 7. Ferma eventuale vecchio server sulla porta 8765 e avvia server_foto.py
    print("4. Avvio del server della Dashboard e apertura nel browser...")
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{PORTA}/api/spegnimento",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=2)
        time.sleep(0.5)
    except Exception:
        pass

    if sys.platform.startswith("win"):
        try:
            subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    f"Get-NetTCPConnection -LocalPort {PORTA} -State Listen -ErrorAction SilentlyContinue | ForEach-Object {{ Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }}",
                ],
                capture_output=True,
                timeout=5,
            )
            time.sleep(0.4)
        except Exception:
            pass

    # Avvia direttamente server_foto.py con l'interprete Python corrente in background
    log_file = open(dest_repost / "dati" / "server_foto.log", "a", encoding="utf-8")
    subprocess.Popen(
        [sys.executable, str(dest_repost / "strumenti" / "server_foto.py"), "--no-browser"],
        cwd=str(dest_repost),
        stdout=log_file,
        stderr=log_file,
        creationflags=CREATE_NO_WINDOW,
    )

    # Attende che il nuovo server risponda (fino a 8 secondi)
    url_dashboard = f"http://127.0.0.1:{PORTA}/repost/gestione-foto.html"
    avviato = False
    for _ in range(25):
        time.sleep(0.35)
        if server_attivo():
            avviato = True
            break

    if not avviato and sys.platform.startswith("win"):
        subprocess.Popen(["wscript.exe", str(vbs_server)], cwd=str(dest_repost))
        for _ in range(15):
            time.sleep(0.4)
            if server_attivo():
                avviato = True
                break

    if "--no-browser" not in sys.argv:
        webbrowser.open(url_dashboard)

    mostra_messaggio_finale(
        "Installazione Completata — Enne Esse Auto",
        f"La Dashboard è stata installata con successo in:\n{dest_root}\n\n"
        "• È stata creata anche l'icona 'Dashboard Enne Esse Auto' sul tuo Desktop.\n"
        "• La Dashboard si è appena aperta automaticamente nel tuo browser!",
    )


if __name__ == "__main__":
    main()
