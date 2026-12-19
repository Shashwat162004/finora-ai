"""Local launcher. Use Stop Finora to end the server."""
import socket, os, subprocess, sys, time, json, webbrowser, urllib.request
from pathlib import Path
from tkinter import Tk, Label, Button, messagebox

root=Path(__file__).resolve().parent
url='http://127.0.0.1:8020'
http=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def up():
    try:
        with http.open(url+'/health',timeout=2) as r:
            return json.load(r).get('desktop') is True
    except Exception:
        return False

def launch():
    if up():
        webbrowser.open(url+'/app')
        return
    win=Tk()
    win.title('Finora AI')
    win.configure(bg='#111428')
    try:
        win.iconbitmap(str(root/'Finora.ico'))
    except Exception:
        pass
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1',8020))==0:
            messagebox.showerror('Finora AI','Port 8020 is busy. If Finora is already starting, give it a moment and open the shortcut again.')
            win.destroy()
            return
    status=Label(win,text='Opening your local workspace…',fg='#6febdc',bg='#111428',padx=32,pady=20)
    status.pack()
    log=Path(os.environ['LOCALAPPDATA'])/'FinoraAI'/'desktop.log'
    with log.open('a',encoding='utf-8') as f:
        print(time.ctime(), 'Launching Finora Desktop',file=f,flush=True)
        proc=subprocess.Popen([str(Path(sys.executable).with_name('python.exe')),'-m','uvicorn','finora_web:app','--host','127.0.0.1','--port','8020','--no-access-log'],cwd=root,env=dict(os.environ,FINORA_NATIVE='1'),stdout=f,stderr=f,stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    def stop():
        if proc.poll() is None:
            proc.terminate()
        win.destroy()
    start=time.monotonic()
    def ready():
        if proc.poll() is not None or time.monotonic()-start>100:
            messagebox.showerror('Finora AI','Could not start. Check port 8020 and '+str(log))
            stop()
        elif up():
            status.config(text='Finora is running. The X button minimizes this window.')
            Button(win,text='Open dashboard',command=lambda:webbrowser.open(url+'/app')).pack(pady=6)
            Button(win,text='Stop Finora',command=stop).pack(pady=12)
            webbrowser.open(url+'/app')
            win.iconify()
            win.after(1500,monitor)
        else:
            win.after(500,ready)
    def monitor():
        code=proc.poll()
        if code is None:
            win.after(1500,monitor)
            return
        with log.open('a',encoding='utf-8') as f:
            print(time.ctime(),'Unexpected server exit',code,file=f)
        win.deiconify()
        messagebox.showerror('Finora AI',f'Server exited ({code}). Open Finora again. Details in {log}')
        win.destroy()
    win.protocol('WM_DELETE_WINDOW',win.iconify)
    win.after(500,ready)
    win.mainloop()

if __name__=='__main__':
    try:
        launch()
    except Exception:
        import traceback
        log=Path(os.environ['LOCALAPPDATA'])/'FinoraAI'/'desktop.log'
        with log.open('a',encoding='utf-8') as f:
            traceback.print_exc(file=f)
        messagebox.showerror('Finora AI','Could not launch Finora. See '+str(log))
