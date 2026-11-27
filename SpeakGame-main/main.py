"""
Speak Right — jogo de vocabulário português-inglês com reconhecimento de voz.
As traduções vêm de vocabulario.json local (sem Google Translate/googletrans).
"""
import json, random, os, re, tempfile, unicodedata, threading, tkinter as tk
from tkinter import messagebox
import sounddevice as sd
import scipy.io.wavfile as wav
import speech_recognition as sr

SAMPLE_RATE, DURATION, MAX_ERRORS = 44100, 4, 3
LEVELS = ("fácil", "médio", "difícil")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VOCAB_PATH = os.path.join(BASE_DIR, "vocabulario.json")

COLORS = {
    "bg": "#101827", "panel": "#182437", "panel2": "#213149",
    "text": "#F1F5F9", "muted": "#9FB0C6", "accent": "#62E6B5",
    "accent2": "#8BA9FF", "danger": "#FF6B7A", "gold": "#FFC857"
}

def load_vocabulary():
    with open(VOCAB_PATH, encoding="utf-8") as f:
        data = json.load(f)
    for mode in ("common", "gamer"):
        if mode not in data: raise ValueError(f"Modo ausente: {mode}")
        for level in LEVELS:
            items = data[mode].get(level)
            if not isinstance(items, list) or not items:
                raise ValueError(f"Lista vazia/inválida: {mode}/{level}")
            for i, item in enumerate(items, 1):
                if not isinstance(item, dict) or not item.get("pt") or not item.get("en") or not item.get("emoji"):
                    raise ValueError(f"Entrada inválida {mode}/{level} #{i}")
                if not isinstance(item.get("accepted", []), list):
                    raise ValueError(f"Alternativas inválidas {mode}/{level} #{i}")
    return data

def normalize_answer(text):
    text = unicodedata.normalize("NFKD", str(text).lower().strip())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    while True:
        stripped = re.sub(r"^(a|an|the)\s+", "", text).strip()
        if stripped == text: break
        text = stripped
    return text

class SpeakRightApp:
    def __init__(self, root):
        self.root = root
        root.title("Speak Right | English speaking game")
        root.configure(bg=COLORS["bg"])
        root.geometry("860x740")
        root.minsize(720, 650)
        root.resizable(True, True)
        self.recognizer = sr.Recognizer()
        self.recognizer.pause_threshold = 0.65
        try:
            self.vocabulary = load_vocabulary()
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            messagebox.showerror("Biblioteca de palavras", f"Erro ao carregar vocabulario.json:\n{exc}")
            root.destroy()
            return
        self.questions=[]; self.score=0; self.errors=0; self.index=0
        self.busy=False; self.playing=False

        # Header
        header=tk.Frame(root,bg=COLORS["bg"])
        header.pack(fill="x", padx=32, pady=(22,12))
        tk.Label(header,text="SPEAK",font=("Segoe UI",11,"bold"),fg=COLORS["accent"],bg=COLORS["bg"]).pack(anchor="w")
        tk.Label(header,text="RIGHT",font=("Segoe UI",30,"bold"),fg=COLORS["text"],bg=COLORS["bg"]).pack(anchor="w")
        self.subtitle=tk.Label(header,text="Treine inglês falando — uma palavra de cada vez.",font=("Segoe UI",11),fg=COLORS["muted"],bg=COLORS["bg"])
        self.subtitle.pack(anchor="w",pady=(1,0))

        # Settings panel
        self.settings=tk.Frame(root,bg=COLORS["panel"],highlightbackground="#2C3D55",highlightthickness=1)
        self.settings.pack(fill="x", padx=32, pady=12)
        tk.Label(self.settings,text="ESCOLHA SUA PARTIDA",font=("Segoe UI",10,"bold"),fg=COLORS["muted"],bg=COLORS["panel"]).pack(anchor="w",padx=18,pady=(15,7))
        self.mode_var=tk.StringVar(value="common")
        self.level_var=tk.StringVar(value="fácil")
        modes=tk.Frame(self.settings,bg=COLORS["panel"]); modes.pack(fill="x",padx=12)
        self.mode_buttons=[]
        for label,val in (("📘  Palavras comuns","common"),("🎮  Modo gamer","gamer")):
            b=self.make_choice(modes,label,self.mode_var,val)
            b.pack(side="left",expand=True,fill="x",padx=5)
            self.mode_buttons.append(b)
        levelf=tk.Frame(self.settings,bg=COLORS["panel"]); levelf.pack(fill="x",padx=12,pady=(8,12))
        self.level_buttons=[]
        for label,val in (("FÁCIL","fácil"),("MÉDIO","médio"),("DIFÍCIL","difícil")):
            b=self.make_choice(levelf,label,self.level_var,val)
            b.pack(side="left",expand=True,fill="x",padx=5)
            self.level_buttons.append(b)
        self.mode_var.trace_add("write",lambda *_: self.refresh_choices())
        self.level_var.trace_add("write",lambda *_: self.refresh_choices())
        self.start_btn=tk.Button(self.settings,text="▶  COMEÇAR",command=self.start_game,bg=COLORS["accent"],fg="#102132",activebackground="#8DF3CC",activeforeground="#102132",font=("Segoe UI",11,"bold"),relief="flat",cursor="hand2",padx=18,pady=10)
        self.start_btn.pack(fill="x",padx=17,pady=(0,16))

        # Stats
        stats=tk.Frame(root,bg=COLORS["bg"]); stats.pack(fill="x",padx=32,pady=(10,8))
        self.score_card,self.score_value=self.stat_card(stats,"⭐ PONTOS","0",COLORS["gold"])
        self.score_card.pack(side="left",expand=True,fill="x",padx=(0,7))
        self.error_card,self.error_value=self.stat_card(stats,"❤️ ERROS","0 / 3",COLORS["danger"])
        self.error_card.pack(side="left",expand=True,fill="x",padx=(7,0))

        # Game panel
        self.game=tk.Frame(root,bg=COLORS["panel"],highlightbackground="#2C3D55",highlightthickness=1)
        self.progress=tk.Canvas(self.game,height=7,bg=COLORS["panel2"],highlightthickness=0)
        self.progress.pack(fill="x",padx=18,pady=(18,12))
        self.progress_fill=self.progress.create_rectangle(0,0,0,7,fill=COLORS["accent"],width=0)
        self.question_count=tk.Label(self.game,text="PERGUNTA 0 / 0",font=("Segoe UI",9,"bold"),fg=COLORS["muted"],bg=COLORS["panel"])
        self.question_count.pack()
        self.emoji=tk.Label(self.game,text="🎙️",font=("Segoe UI Emoji",76),fg=COLORS["text"],bg=COLORS["panel"])
        self.emoji.pack(pady=(15,4))
        self.word=tk.Label(self.game,text="Sua palavra aparecerá aqui",font=("Segoe UI",24,"bold"),fg=COLORS["text"],bg=COLORS["panel"])
        self.word.pack(pady=4)
        self.prompt=tk.Label(self.game,text="Diga a tradução em inglês",font=("Segoe UI",11),fg=COLORS["muted"],bg=COLORS["panel"])
        self.prompt.pack(pady=(0,14))
        self.record_btn=tk.Button(self.game,text="🎤  FALAR RESPOSTA",command=self.record_answer,bg=COLORS["accent2"],fg="#101827",activebackground="#ADC2FF",font=("Segoe UI",11,"bold"),relief="flat",cursor="hand2",padx=20,pady=11)
        self.record_btn.pack(pady=(0,14))
        self.status=tk.Label(root,text="Escolha o modo e a dificuldade acima para iniciar.",font=("Segoe UI",10),fg=COLORS["muted"],bg=COLORS["bg"],wraplength=760)
        self.status.pack(pady=(12,20))
        self.refresh_choices()

    def make_choice(self,parent,label,var,value):
        return tk.Radiobutton(parent,text=label,variable=var,value=value,indicatoron=0,selectcolor=COLORS["panel2"],bg=COLORS["panel2"],fg=COLORS["muted"],activebackground=COLORS["panel2"],activeforeground=COLORS["text"],font=("Segoe UI",10,"bold"),relief="flat",cursor="hand2",padx=8,pady=9)

    def refresh_choices(self):
        for b in getattr(self,"mode_buttons",[])+getattr(self,"level_buttons",[]):
            selected=b.cget("value") in (self.mode_var.get(),self.level_var.get())
            b.configure(bg=COLORS["accent"] if selected else COLORS["panel2"],
                       fg="#102132" if selected else COLORS["muted"],
                       selectcolor=COLORS["accent"] if selected else COLORS["panel2"])

    def stat_card(self,parent,label,value,color):
        card=tk.Frame(parent,bg=COLORS["panel"],highlightbackground="#2C3D55",highlightthickness=1)
        tk.Label(card,text=label,font=("Segoe UI",9,"bold"),fg=COLORS["muted"],bg=COLORS["panel"]).pack(anchor="w",padx=14,pady=(10,1))
        val=tk.Label(card,text=value,font=("Segoe UI",20,"bold"),fg=color,bg=COLORS["panel"])
        val.pack(anchor="w",padx=14,pady=(0,10))
        return card,val

    def start_game(self):
        mode,level=self.mode_var.get(),self.level_var.get()
        self.questions=list(self.vocabulary[mode][level]); random.shuffle(self.questions)
        self.score=self.errors=self.index=0; self.playing=True
        self.start_btn.configure(state="disabled")
        for b in self.mode_buttons+self.level_buttons: b.configure(state="disabled")
        self.game.pack(fill="x",padx=32,pady=12)
        self.subtitle.configure(text=("Modo gamer • Minecraft, Terraria e Roblox" if mode=="gamer" else "Modo de palavras comuns")+f" • {level.capitalize()}")
        self.status.configure(text="Partida iniciada. Pressione falar quando estiver pronto.",fg=COLORS["accent"])
        self.update_stats(); self.show_question()

    def update_stats(self):
        self.score_value.configure(text=str(self.score)); self.error_value.configure(text=f"{self.errors} / {MAX_ERRORS}")

    def show_question(self):
        if not self.playing:return
        if self.errors>=MAX_ERRORS or self.index>=len(self.questions):
            self.finish_game(); return
        item=self.questions[self.index]
        self.emoji.configure(text=item.get("emoji","🔤"))
        self.word.configure(text=item["pt"].capitalize())
        self.question_count.configure(text=f"PERGUNTA {self.index+1} / {len(self.questions)}")
        pct=(self.index/len(self.questions))*100 if self.questions else 0
        self.progress.coords(self.progress_fill,0,0,self.progress.winfo_width()*pct/100,7)
        self.progress.bind("<Configure>",self.resize_progress)
        self.record_btn.configure(state="normal",text="🎤  FALAR RESPOSTA")
        self.status.configure(text="Diga a tradução em inglês. A gravação dura 4 segundos.",fg=COLORS["muted"])

    def resize_progress(self,event):
        if self.questions:
            pct=self.index/len(self.questions)
            self.progress.coords(self.progress_fill,0,0,event.width*pct,7)

    def record_answer(self):
        if self.busy or not self.playing:return
        self.busy=True
        self.record_btn.configure(state="disabled",text="●  GRAVANDO...")
        self.status.configure(text="Gravando... fale a palavra em inglês agora.",fg=COLORS["gold"])
        threading.Thread(target=self.record_worker,daemon=True).start()

    def record_worker(self):
        temp_path=None
        try:
            data=sd.rec(int(DURATION*SAMPLE_RATE),samplerate=SAMPLE_RATE,channels=1,dtype="int16")
            sd.wait()
            if data is None or not data.size or not data.any():
                raise RuntimeError("Nenhum áudio capturado. Verifique o microfone.")
            with tempfile.NamedTemporaryFile(suffix=".wav",delete=False) as tmp: temp_path=tmp.name
            wav.write(temp_path,SAMPLE_RATE,data)
            with sr.AudioFile(temp_path) as src: audio=self.recognizer.record(src)
            spoken=self.recognizer.recognize_google(audio,language="en-US")
            self.root.after(0,lambda s=spoken:self.process_result(s))
        except sr.UnknownValueError:
            self.root.after(0,lambda:self.process_failure("Não reconheci a fala. Tente falar mais claramente.",penalize=True))
        except sr.RequestError as exc:
            self.root.after(0,lambda e=str(exc):self.process_failure(f"Serviço de reconhecimento indisponível/internet: {e}",penalize=False))
        except Exception as exc:
            self.root.after(0,lambda e=str(exc):self.process_failure(f"Falha de gravação ou microfone: {e}",penalize=False))
        finally:
            if temp_path and os.path.exists(temp_path):
                try: os.remove(temp_path)
                except OSError: pass

    def process_result(self,spoken):
        if not self.playing:return
        item=self.questions[self.index]
        accepted=[normalize_answer(a) for a in item.get("accepted",[]) if a]
        accepted.append(normalize_answer(item["en"]))
        if normalize_answer(spoken) in accepted:
            self.score+=1
            self.status.configure(text=f"✓ Acertou! Reconhecido: “{spoken}” • +1 ponto",fg=COLORS["accent"])
        else:
            self.errors+=1
            self.status.configure(text=f"Resposta: “{spoken}”. Esperada: {item['en']}",fg=COLORS["danger"])
        self.index+=1; self.busy=False; self.update_stats(); self.show_question()

    def process_failure(self,message,penalize):
        if not self.playing:return
        if penalize:
            self.errors+=1; self.index+=1
        self.busy=False
        self.status.configure(text=message,fg=COLORS["danger"] if penalize else COLORS["gold"])
        self.update_stats()
        self.show_question()

    def finish_game(self):
        self.playing=False; self.busy=False
        self.record_btn.configure(state="disabled",text="PARTIDA FINALIZADA")
        messagebox.showinfo("Fim de jogo",f"Partida concluída!\n\nPontos: {self.score}\nErros: {self.errors}/{MAX_ERRORS}\nPerguntas: {min(self.index,len(self.questions))}/{len(self.questions)}")
        self.game.pack_forget()
        self.start_btn.configure(state="normal",text="↻  JOGAR NOVAMENTE")
        for b in self.mode_buttons+self.level_buttons: b.configure(state="normal")
        self.subtitle.configure(text="Treine inglês falando — uma palavra de cada vez.")
        self.status.configure(text="Escolha modo e dificuldade para uma nova partida.",fg=COLORS["muted"])

if __name__=="__main__":
    root=tk.Tk()
    app=SpeakRightApp(root)
    root.mainloop()
#use isso para iniciar
#pip install -r requirements.txt
#python main.py