import argparse
import math
from pathlib import Path
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from jezgra import (add, sub, mul, norm, load_obj, load_points, normalize_mesh, spline_at, frame_for)
from prikaz import CanvasRenderer

# ovdje pamtimo stanje mini aplikacije, obradimo korisnicke naredbe i pokrenemo racunanje svakog prikaza
# (koji je model ucitan, di smo na putanji, je li animacija pauzirana, koja je metoda orijentacije odabrana,
# kako je postavljena kamera...)


BASE = Path(__file__).resolve().parent
SAMPLES_PER_SEGMENT = 45       # glatkoca nacrtane linije (koliko gusto zelimo)
FRAME_MS = 16                 # ciljano trajanje kadra (ukljucuje vrijeme crtanja)
METHODS = {"Os-kut": "axis_angle", "DCM": "dcm"}
BG = "#101b2b"

# _load_scene() poziva load_points(), load_obj() i normalize_mesh() pa unaprijed racuna uzorke putanje
# tick() azurira parametar q prema proteklom vremenu
# redraw() poziva spline_at() i frame_for()w
# draw_scene() preko apply_frame() racuna svjetske vrhove te ih pomocu project() prikazuje na Canvasu

class Application:
    def __init__(self, root, obj_path, path_path):
        self.root = root
        self.obj_path, self.path_path = Path(obj_path), Path(path_path)
        self.ready = False
        self.running = True       # treba li pomicati q automatski
        self.q = 0.0              # globalni parametar: indeks segmenta + lokalni t
        self.last_time = time.perf_counter()  # vrijeme zadnjeg poziva vremena
        self.previous_frames = {}  # zadnja orijentacija za svaku metodu (rezerva kod tangente 0)
        self.drag_start = None
        self.syncing_slider = False
        self.yaw = math.radians(35)
        self.elevation = math.radians(18)
        self.zoom = 1.05

        self.method = tk.StringVar(value="Os-kut")
        self.compare = tk.BooleanVar(value=False)
        self.show_controls = tk.BooleanVar(value=True)
        self.show_axes = tk.BooleanVar(value=True)
        self.speed = tk.DoubleVar(value=0.45)      # br segmentnih parametara / s (brzina promjene parametara)
        self.model_scale = 2.5
        self.tangent_length = 4.0
        self.seek_value = tk.DoubleVar(value=0.0)

        self._build_ui()
        self.renderers = {canvas: CanvasRenderer(canvas) for canvas in self.canvases}
        self._load_scene(initial=True)
        self.ready = True
        self.redraw()
        self.root.after(FRAME_MS, self.tick)

    # sucelje
    # promjene ovdje ne mijenjaju b-splajn ni izracun rotacije
    def _build_ui(self):
        self.root.title("RA · Vježba 1 · Praćenje putanje")
        self.root.geometry("1180x800")
        self.root.minsize(950, 650)
        toolbar = ttk.Frame(self.root, padding=(10, 10, 10, 4))
        toolbar.pack(fill="x")
        self.pause_button = ttk.Button(toolbar, text="Pauza [razmak]", command=self.toggle)
        self.pause_button.pack(side="left", padx=(0, 5))
        for text, command in [
            ("Početak", self.restart),
            ("Učitaj OBJ...", self.open_obj),
            ("Učitaj putanju...", self.open_path),
            ("Ponovno učitaj [R]", self.reload),
        ]:
            ttk.Button(toolbar, text=text, command=command).pack(side="left", padx=3)
        settings = ttk.Frame(self.root, padding=(10, 3, 10, 3))
        settings.pack(fill="x")
        ttk.Label(settings, text="Orijentacija:").pack(side="left")
        chooser = ttk.Combobox(settings, textvariable=self.method, values=list(METHODS), state="readonly", width=15)
        chooser.pack(side="left", padx=(5, 12))
        chooser.bind("<<ComboboxSelected>>", lambda event: self.redraw())
        for label, variable in [
            ("Usporedi os-kut i DCM", self.compare),
            ("Kontrolne točke", self.show_controls),
            ("Lokalne osi", self.show_axes),
        ]:
            ttk.Checkbutton(settings, text=label, variable=variable, command=self.redraw).pack(side="left", padx=7)

        speed_row = ttk.Frame(self.root, padding=(10, 4, 10, 4))
        speed_row.pack(fill="x")

        ttk.Label(speed_row, text="Brzina (q/s):").pack(side="left")
        ttk.Scale(speed_row, from_=0.05, to=2.0, variable=self.speed).pack(side="left", fill="x", expand=True, padx=10)

        seek_row = ttk.Frame(self.root, padding=(10, 1, 10, 5))
        seek_row.pack(fill="x")
        ttk.Label(seek_row, text="Položaj q:").pack(side="left")
        self.seek_slider = ttk.Scale(seek_row, from_=0, to=1, variable=self.seek_value, command=self.seek)
        self.seek_slider.pack(side="left", fill="x", expand=True, padx=8)
        self.position_label = ttk.Label(seek_row, width=27, anchor="e")
        self.position_label.pack(side="right")

        view_area = ttk.Frame(self.root, padding=(10, 0, 10, 0))
        view_area.pack(fill="both", expand=True)
        self.canvases = []
        for _ in range(2):
            canvas = tk.Canvas(view_area, background=BG, highlightthickness=0)
            canvas.bind("<Configure>", lambda event: self.redraw())
            canvas.bind("<ButtonPress-1>", self.begin_drag)
            canvas.bind("<B1-Motion>", self.drag)
            canvas.bind("<MouseWheel>", self.wheel)
            canvas.bind("<Button-4>", lambda event: self.zoom_by(1.1))
            canvas.bind("<Button-5>", lambda event: self.zoom_by(1 / 1.1))
            self.canvases.append(canvas)
        self.canvases[0].pack(side="left", fill="both", expand=True)
        self.root.bind("<space>", self.toggle)
        self.root.bind("r", self.reload)
        self.root.bind("R", self.reload)

    # citamo datoteke, pripremamo model i uzorkojemo putanju
    # ovo cemo pozvat kad pokrecemo, kad zelimo drugi model i ako zelimo restart
    def _load_scene(self, initial=False):
        try:
            points = load_points(self.path_path)
            mesh = normalize_mesh(load_obj(self.obj_path), extent=3.0)
        except (OSError, ValueError) as error:
            messagebox.showerror("Datoteka se ne može učitati", str(error), parent=self.root)
            if initial:
                self.root.destroy()
                raise SystemExit(1) from error
            return False
        # kontrolne tocke b splajna + vrhovi objekta
        self.points, self.mesh = points, mesh
        self.segment_count = len(points) - 3
        # curve za crtanje linije putanje
        # za 9 segmenata i 45 podjela po segmentu imamo 9*45+1=406 tocaka
        # ovaj +1 je za kraj
        # sa [0] uzimamo polozaj za vr parametra
        self.curve = [
            spline_at(points, j / SAMPLES_PER_SEGMENT)[0]
            for j in range(self.segment_count * SAMPLES_PER_SEGMENT + 1)
        ]
        lo = tuple(min(p[k] for p in points) for k in range(3))
        hi = tuple(max(p[k] for p in points) for k in range(3))
        self.center = mul(add(lo, hi), 0.5)
        self.radius = max(norm(sub(hi, lo)) / 2, 1.0)
        self.seek_slider.configure(to=self.segment_count)
        self.q, self.previous_frames = 0.0, {}
        self.last_time = time.perf_counter()

        return True

    def open_obj(self):
        was_running, self.running = self.running, False
        chosen = filedialog.askopenfilename(title="Odaberi OBJ", initialdir=self.obj_path.parent,
                                            filetypes=[("OBJ modeli", "*.obj"), ("Sve datoteke", "*")])
        if chosen:
            old = self.obj_path
            self.obj_path = Path(chosen)
            if not self._load_scene():
                self.obj_path = old
        self.running = was_running
        self.last_time = time.perf_counter()
        self.redraw()

    def open_path(self):
        was_running, self.running = self.running, False
        chosen = filedialog.askopenfilename(title="Odaberi kontrolne točke: x y z po retku", initialdir=self.path_path.parent,
                                            filetypes=[("Tekst", "*.txt"), ("Sve datoteke", "*")])
        if chosen:
            old = self.path_path
            self.path_path = Path(chosen)
            if not self._load_scene():
                self.path_path = old
        self.running = was_running
        self.last_time = time.perf_counter()
        self.redraw()

    def reload(self, event=None):
        was_running, self.running = self.running, False
        self._load_scene()
        self.running = was_running
        self.last_time = time.perf_counter()
        self.redraw()

    # mjerimo dt kao stvarno proteklo vrijeme, pomicemo q i zaustavljamo se na kraju
    def tick(self):
        now = time.perf_counter() # za mjerenje vremena
        dt = now - self.last_time
        self.last_time = now
        if self.running:
            # brzina govori koliko se brzo mijenja parametar q
            # time pokret ne ovisi samo o broju iscrtanih slika
            # min zaustavlja parametar na kraju
            self.q = min(self.q + self.speed.get() * dt, self.segment_count)
            if self.q >= self.segment_count:
                self.running = False       # otvorena spirala => zaustavi se na kraju
            self.redraw()
        # cilj je ukupni kadar od oko 16 ms (crtanje je dio tog vremena)
        # ako je vec trajalo dulje, prepustimo Tk-u obradu dogadjaja pa nastavimo
        spent_ms = (time.perf_counter() - now) * 1000
        self.root.after(max(1, int(FRAME_MS - spent_ms)), self.tick)

    def toggle(self, event=None):
        if self.q >= self.segment_count and not self.running:
            self.q = 0.0
            self.previous_frames = {}
        self.running = not self.running
        self.last_time = time.perf_counter()
        self.redraw()
        return "break"

    def restart(self):
        self.q, self.previous_frames = 0.0, {}
        self.last_time = time.perf_counter()
        self.redraw()

    def seek(self, value):
        if self.ready and not self.syncing_slider:
            self.running = False
            self.q = float(value)
            self.redraw()

    def begin_drag(self, event):
        self.drag_start = (event.x, event.y)

    def drag(self, event):
        if self.drag_start:
            dx, dy = event.x - self.drag_start[0], event.y - self.drag_start[1]
            self.yaw += dx * 0.008
            self.elevation = max(-1.5, min(1.5, self.elevation + dy * 0.008))
            self.drag_start = (event.x, event.y)
            self.redraw()

    def wheel(self, event):
        if event.delta:
            self.zoom_by(1.12 if event.delta > 0 else 1 / 1.12)

    def zoom_by(self, factor):
        self.zoom = max(0.25, min(8.0, self.zoom * factor))
        self.redraw()

    # tick pomice q, a redraw prikazuje stanje koje tom q odgovara
    # kad mijenjamo kameru, metodu, velicinu modela, rucni pomak klizaca...
    # svaki kadar primjenjuje rotaciju na izvorne lokalne vrhove
    def redraw(self):
        if not self.ready:
            return
        second = self.canvases[1]
        if self.compare.get() and not second.winfo_manager():
            second.pack(side="left", fill="both", expand=True, padx=(2, 0))
        elif not self.compare.get() and second.winfo_manager():
            second.pack_forget()
        # pozicija i derivacije
        position, d1, d2 = spline_at(self.points, self.q)
        # prikazujemo li jednu metodu ili obe
        methods = ["axis_angle", "dcm"] if self.compare.get() else [METHODS[self.method.get()]]
        for canvas, method in zip(self.canvases, methods):
            # koordinantni okvir (tri osi koje opisuju orijentaciju modela)
            # odnosno di u svijetu pokazuju lokalne X,Y,Z osi modela
            frame = frame_for(d1, d2, method, self.previous_frames.get(method))
            # spremimo kao posljednju poznatu orijentaciju te metode
            self.previous_frames[method] = frame
            # posaljemo sve potrebno na crtanje
            self.draw_scene(canvas, method, position, d1, frame)
        segment = min(int(self.q), self.segment_count - 1)
        local_t = self.q - segment
        self.syncing_slider = True
        self.seek_value.set(self.q)
        self.syncing_slider = False
        self.position_label.configure(text=f"segment {segment + 1}/{self.segment_count} · t = {local_t:.3f}")
        self.pause_button.configure(text="Pauza [razmak]" if self.running else "Nastavi [razmak]")

    def draw_scene(self, canvas, method, position, d1, frame):
        # prikaz cuva Canvas objekte i mijenja njihove koordinate
        self.renderers[canvas].draw(self, method, position, d1, frame)


def main():
    parser = argparse.ArgumentParser(description="Praćenje uniformne kubne B-splajn putanje")
    parser.add_argument("--obj", type=Path, default=BASE / "podatci" / "avion.obj")
    parser.add_argument("--path", type=Path, default=BASE / "podatci" / "spirala.txt")
    args = parser.parse_args()
    root = tk.Tk() # otvaramo glavni prozor
    Application(root, args.obj, args.path) # stvaramo objekt
    root.mainloop() # pokrece se obrada dogadjaja


if __name__ == "__main__":
    main()
