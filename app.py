import json
import os
import queue
import sys
import threading
import time
import tkinter as tk

import pythoncom
import sounddevice as sd
import vosk
import win32com.client
from llama_cpp import Llama


def get_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = get_base_dir()
LLM_PATH = os.path.join(BASE_DIR, "models", "gemma-3-1b-it-Q4_K_M.gguf")
VOSK_PATH = os.path.join(BASE_DIR, "models", "vosk-model-small-en-us-0.15")
ICON_PATH = os.path.join(BASE_DIR, "tesserax.ico")

SAMPLE_RATE = 16000
BLOCK_SIZE = 4000

audio_queue: queue.Queue[bytes] = queue.Queue()
is_speaking = threading.Event()
stop_event = threading.Event()


class FloatingDotGUI:
    """Minimal circular floating assistant with dot eyes, line mouth, exit button, and floating captions."""

    TRANSPARENT_BG = "#010101"
    COLORS = {
        "loading": "#64748b",    # Slate gray
        "listening": "#38bdf8",  # Cyan
        "thinking": "#fbbf24",   # Amber
        "speaking": "#4ade80",   # Green
        "error": "#f87171",      # Red
    }

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Tesserax AI") # Added author creds
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", self.TRANSPARENT_BG)
        self.root.configure(bg=self.TRANSPARENT_BG)

        # Apply newly generated tesserax.ico
        if os.path.exists(ICON_PATH):
            try:
                self.root.iconbitmap(ICON_PATH)
            except Exception:
                pass

        self.size = 110
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = screen_w - self.size - 16
        y = (screen_h - self.size) // 2
        self.root.geometry(f"{self.size}x{self.size}+{x}+{y}")

        self.canvas = tk.Canvas(
            self.root,
            width=self.size,
            height=self.size,
            bg=self.TRANSPARENT_BG,
            highlightthickness=0,
        )
        self.canvas.pack()

        self.state = "loading"
        self.anim_step = 0
        self.drag_x = 0
        self.drag_y = 0
        self._hide_job = None

        # Main circle (face body)
        self.body = self.canvas.create_oval(
            12, 16, 94, 98,
            fill="#111827",
            outline=self.COLORS["loading"],
            width=3,
        )

        # Dot eyes
        self.left_eye = self.canvas.create_oval(36, 44, 44, 52, fill="#f8fafc", outline="")
        self.right_eye = self.canvas.create_oval(62, 44, 70, 52, fill="#f8fafc", outline="")

        # Line mouth
        self.mouth = self.canvas.create_line(
            41, 68, 65, 68,
            fill="#f8fafc",
            width=3,
            capstyle=tk.ROUND,
        )

        # Circular exit button (top-right edge)
        self.exit_circle = self.canvas.create_oval(
            78, 8, 102, 32,
            fill="#ef4444",
            outline="#111827",
            width=2,
            tags="exit_btn",
        )
        self.exit_x = self.canvas.create_text(
            90, 20,
            text="×",
            fill="#ffffff",
            font=("Segoe UI", 11, "bold"),
            tags="exit_btn",
        )

        self.canvas.tag_bind("exit_btn", "<Button-1>", self.on_exit)
        self.canvas.tag_bind("exit_btn", "<Enter>", lambda e: self.canvas.itemconfig(self.exit_circle, fill="#dc2626"))
        self.canvas.tag_bind("exit_btn", "<Leave>", lambda e: self.canvas.itemconfig(self.exit_circle, fill="#ef4444"))

        self.canvas.bind("<Button-1>", self.start_drag)
        self.canvas.bind("<B1-Motion>", self.do_drag)

        # Floating caption bubble (positioned to the left of the dot)
        self.caption_win = tk.Toplevel(self.root)
        self.caption_win.overrideredirect(True)
        self.caption_win.attributes("-topmost", True)
        self.caption_win.attributes("-alpha", 0.92)
        self.caption_win.configure(bg="#111827")

        if os.path.exists(ICON_PATH):
            try:
                self.caption_win.iconbitmap(ICON_PATH)
            except Exception:
                pass

        self.caption_frame = tk.Frame(
            self.caption_win,
            bg="#111827",
            highlightbackground="#334155",
            highlightthickness=1,
            padx=10,
            pady=6,
        )
        self.caption_frame.pack()

        self.caption_speaker = tk.Label(
            self.caption_frame,
            text="",
            fg="#38bdf8",
            bg="#111827",
            font=("Segoe UI", 8, "bold"),
            anchor="w",
            justify="left",
        )
        self.caption_speaker.pack(fill="x")

        self.caption_label = tk.Label(
            self.caption_frame,
            text="",
            fg="#f8fafc",
            bg="#111827",
            font=("Segoe UI", 10),
            wraplength=240,
            justify="left",
            anchor="w",
        )
        self.caption_label.pack(fill="x")

        self.caption_win.withdraw()  # Hidden until someone speaks

        self._animate()

    def _position_caption(self):
        self.caption_win.update_idletasks()
        cap_w = self.caption_win.winfo_reqwidth()
        cap_h = self.caption_win.winfo_reqheight()

        dot_x = self.root.winfo_x()
        dot_y = self.root.winfo_y()

        # Place to the left of the dot; flip to right if near the left screen edge
        x = dot_x - cap_w - 8
        if x < 10:
            x = dot_x + self.size + 8
        y = dot_y + (self.size - cap_h) // 2
        self.caption_win.geometry(f"+{x}+{y}")

    def show_caption(self, speaker: str, text: str, color: str = "#38bdf8", auto_hide_ms: int | None = None):
        self.root.after(0, self._apply_caption, speaker, text, color, auto_hide_ms)

    def _apply_caption(self, speaker: str, text: str, color: str, auto_hide_ms: int | None):
        if stop_event.is_set():
            return
        if self._hide_job is not None:
            self.root.after_cancel(self._hide_job)
            self._hide_job = None

        self.caption_speaker.config(text=speaker, fg=color)
        self.caption_label.config(text=text)
        self.caption_frame.config(highlightbackground=color)
        self.caption_win.deiconify()
        self._position_caption()

        if auto_hide_ms:
            self._hide_job = self.root.after(auto_hide_ms, self.caption_win.withdraw)

    def start_drag(self, event):
        if "exit_btn" in self.canvas.gettags("current"):
            return
        self.drag_x = event.x
        self.drag_y = event.y

    def do_drag(self, event):
        if "exit_btn" in self.canvas.gettags("current"):
            return
        x = self.root.winfo_x() + (event.x - self.drag_x)
        y = self.root.winfo_y() + (event.y - self.drag_y)
        self.root.geometry(f"+{x}+{y}")
        if self.caption_win.state() == "normal":
            self._position_caption()

    def set_state(self, new_state: str):
        self.root.after(0, self._apply_state, new_state)

    def _apply_state(self, new_state: str):
        self.state = new_state
        color = self.COLORS.get(new_state, "#38bdf8")
        self.canvas.itemconfig(self.body, outline=color)

    def _animate(self):
        if stop_event.is_set():
            return

        self.anim_step = (self.anim_step + 1) % 40

        if self.state == "speaking":
            offset = 5 if (self.anim_step % 4 < 2) else 0
            self.canvas.coords(self.mouth, 41 + offset, 68, 65 - offset, 68)
        elif self.state == "thinking":
            self.canvas.coords(self.mouth, 48, 68, 58, 68)
        else:
            self.canvas.coords(self.mouth, 41, 68, 65, 68)

        if self.anim_step == 38:
            self.canvas.coords(self.left_eye, 36, 47, 44, 49)
            self.canvas.coords(self.right_eye, 62, 47, 70, 49)
        else:
            self.canvas.coords(self.left_eye, 36, 44, 44, 52)
            self.canvas.coords(self.right_eye, 62, 44, 70, 52)

        self.root.after(100, self._animate)

    def on_exit(self, event=None):
        stop_event.set()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


class Speaker:
    def __init__(self, gui: FloatingDotGUI, rate: int = 1, volume: int = 100):
        self.gui = gui
        self.voice = win32com.client.Dispatch("SAPI.SpVoice")
        self.voice.Rate = rate
        self.voice.Volume = volume

    def say(self, text: str) -> None:
        if not text.strip() or stop_event.is_set():
            return
        is_speaking.set()
        self.gui.set_state("speaking")
        self.gui.show_caption("Tesserax AI", text, color="#4ade80", auto_hide_ms=None)
        try:
            self.voice.Speak(text)
        finally:
            time.sleep(0.35)
            while not audio_queue.empty():
                try:
                    audio_queue.get_nowait()
                except queue.Empty:
                    break
            is_speaking.clear()
            if not stop_event.is_set():
                self.gui.set_state("listening")
                self.gui.show_caption("Tesserax AI", text, color="#4ade80", auto_hide_ms=5000)


def audio_callback(indata, frames, time_info, status) -> None:
    if not is_speaking.is_set() and not stop_event.is_set():
        audio_queue.put(bytes(indata))


def assistant_worker(gui: FloatingDotGUI) -> None:
    pythoncom.CoInitialize()
    try:
        gui.show_caption("TESSERAX AI", "Loading models...", color="#64748b")
        if not os.path.isfile(LLM_PATH) or not os.path.isdir(VOSK_PATH):
            gui.set_state("error")
            gui.show_caption("ERROR", "Model files missing in models/ folder.", color="#f87171")
            return

        speaker = Speaker(gui, rate=1)
        vosk.SetLogLevel(-1)
        stt_model = vosk.Model(VOSK_PATH)
        recognizer = vosk.KaldiRecognizer(stt_model, SAMPLE_RATE)

        llm = Llama(
            model_path=LLM_PATH,
            n_ctx=1024,
            n_threads=min(4, max(2, os.cpu_count() or 2)),
            verbose=False,
        )

        messages = [
            {
                "role": "system",
                "content": (
                    "You are Tesserax, a concise, helpful offline voice assistant. "
                    "Keep answers under 3 short sentences. Do not use markdown, "
                    "bullet points, or special symbols since your output is spoken aloud."
                ),
            }
        ]

        speaker.say("Tesserax ready.")
        last_partial = ""

        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=BLOCK_SIZE,
            dtype="int16",
            channels=1,
            callback=audio_callback,
        ):
            while not stop_event.is_set():
                try:
                    data = audio_queue.get(timeout=0.2)
                except queue.Empty:
                    continue

                if recognizer.AcceptWaveform(data):
                    result = json.loads(recognizer.Result())
                    user_text = result.get("text", "").strip()
                    last_partial = ""

                    if not user_text or len(user_text) < 2:
                        continue

                    gui.show_caption("YOU", user_text, color="#38bdf8")

                    if user_text.lower() in {"exit", "quit", "stop assistant", "goodbye"}:
                        speaker.say("Goodbye.")
                        gui.root.after(0, gui.on_exit)
                        break

                    gui.set_state("thinking")
                    messages.append({"role": "user", "content": user_text})
                    if len(messages) > 13:
                        messages = [messages[0]] + messages[-12:]

                    try:
                        response = llm.create_chat_completion(
                            messages=messages,
                            max_tokens=150,
                            temperature=0.6,
                        )
                        reply = response["choices"][0]["message"]["content"].strip()
                    except Exception:
                        reply = "Sorry, I had trouble answering that."

                    messages.append({"role": "assistant", "content": reply})
                    speaker.say(reply)
                    recognizer.Reset()
                else:
                    partial = json.loads(recognizer.PartialResult()).get("partial", "").strip()
                    if partial and partial != last_partial:
                        last_partial = partial
                        gui.show_caption("YOU", partial + "...", color="#38bdf8")

    except Exception as exc:
        gui.set_state("error")
        gui.show_caption("ERROR", str(exc)[:120], color="#f87171")
    finally:
        pythoncom.CoUninitialize()


if __name__ == "__main__":
    gui = FloatingDotGUI()
    worker = threading.Thread(target=assistant_worker, args=(gui,), daemon=True)
    worker.start()
    gui.run()

