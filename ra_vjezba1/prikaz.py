import math

from jezgra import add, mul, dot, norm, unit, apply_frame

# ovdje pretvaramo izracunate 3D polozaje u tocke koje gledamona ekranu i azuriramo nacrtane crte


COLORS = {"bg": "#101b2b", "path": "#43d9cd", "control": "#596b85", "model": "#f0f5ff", "tangent": "#ffdb69"}


def edge_trails(vertex_count, edges, max_edges=256):
    # povezivanje bridova radi manjeg broja poziva
    if max_edges < 1:
        raise ValueError("max_edges mora biti pozitivan.")
    neighbours = [[] for _ in range(vertex_count)]
    for edge_id, (a, b) in enumerate(edges):
        # za svaki vrh zaseban popis mogucih nastavaka
        # brid a-b moze se obic iz oba smjera pa zapisemo oba vrha
        neighbours[a].append((b, edge_id))
        neighbours[b].append((a, edge_id))
    # je li brid vec iskoristen
    used = [False] * len(edges)
    starts = [i for i, links in enumerate(neighbours) if len(links) % 2]
    starts.extend(range(vertex_count))
    trails = []
    for start in starts:
        while neighbours[start]:
            current, trail = start, [start]
            while neighbours[current]:
                following, edge_id = neighbours[current].pop()
                if used[edge_id]:
                    continue
                used[edge_id] = True
                trail.append(following)
                current = following
                if len(trail) == max_edges + 1:
                    trails.append(tuple(trail))
                    trail = [current]
            if len(trail) > 1:
                trails.append(tuple(trail))
    return trails


class CanvasRenderer:
    def __init__(self, canvas):
        self.canvas = canvas
        self.mesh = None
        self.trails = []
        self.model_items = []
        self.static_key = None
        self.overlay = None

    def _make_overlay(self):
        # jednom se stvaraju lokalne osi, oznake X,Y,Z, trenutnu tangentu, tockicu polozaja, zaglavlje
        canvas = self.canvas
        axes, labels = [], []
        for color, label in zip(["#ff6c79", "#79dd8c", "#70a9ff"], "XYZ"):
            axes.append(canvas.create_line(0, 0, 0, 0, fill=color, width=2, arrow="last", tags="overlay"))
            labels.append(canvas.create_text(0, 0, text=label, fill=color, font=("Arial", 10, "bold"), tags="overlay"))
        tangent = canvas.create_line(0, 0, 0, 0, fill=COLORS["tangent"], width=3, arrow="last", tags="overlay")
        marker = canvas.create_oval(0, 0, 0, 0, fill=COLORS["tangent"], outline="", tags="overlay")
        header = canvas.create_rectangle(0, 0, 1, 27, fill=COLORS["bg"], outline="", tags=("overlay", "header"))
        title = canvas.create_text(15, 16, text="", fill=COLORS["model"], anchor="w", font=("Arial", 12, "bold"), tags=("overlay", "header"))
        self.overlay = (axes, labels, tangent, marker, header, title)

    def draw(self, app, method, position, d1, frame):
        canvas = self.canvas
        width, height = max(canvas.winfo_width(), 100), max(canvas.winfo_height(), 100)
        # kamera se ne mijenja od jednog brida do drugog, sin/cos i skalu
        # zato racunamo jednom po prikazu, a ne dva puta za svaki brid
        sy, cy = math.sin(app.yaw), math.cos(app.yaw)
        se, ce = math.sin(app.elevation), math.cos(app.elevation)
        pixels = min(width - 50, height - 85) * app.zoom / (2.2 * app.radius)
        right = (pixels * cy, -pixels * sy, 0.0)
        up = (pixels * sy * se, pixels * cy * se, -pixels * ce)
        offset_x = width / 2 - dot(app.center, right)
        offset_y = (height + 32) / 2 - dot(app.center, up)

        def project(p):
            return offset_x + p[0] * right[0] + p[1] * right[1], offset_y + p[0] * up[0] + p[1] * up[1] + p[2] * up[2]

        show_controls = app.show_controls.get()
        show_axes = app.show_axes.get()
        tangent_length = app.tangent_length
        model_scale = app.model_scale
        if self.overlay is None:
            self._make_overlay()
        if self.mesh is not app.mesh:
            self.mesh = app.mesh
            canvas.delete("model")
            self.trails = edge_trails(len(app.mesh.vertices), app.mesh.edges)
            # tanka crta cuva citljivost guste mreze, svi bridovi su prisutni
            line_width = 1 if len(app.mesh.edges) > 1500 else 2
            self.model_items = [
                canvas.create_line(0, 0, 0, 0,
                fill=COLORS["model"], width=line_width, joinstyle="round",
                smooth=False, tags="model") for _ in self.trails
            ]
            canvas.tag_raise("overlay")
        static_key = (id(app.points), width, height, app.yaw, app.elevation, app.zoom, app.center, app.radius, show_controls)
        if static_key != self.static_key:
            self.static_key = static_key
            canvas.delete("static")
            if show_controls:
                for a, b in zip(app.points, app.points[1:]):
                    canvas.create_line(*project(a), *project(b), fill=COLORS["control"], dash=(3, 4), tags="static")
                for i, point in enumerate(app.points):
                    x, y = project(point)
                    canvas.create_oval(x-3, y-3, x+3, y+3, fill="#a3afc2", outline="", tags="static")
                    canvas.create_text(x+8, y, text=str(i+1), fill="#a3afc2", anchor="w", font=("Arial", 9), tags="static")
            canvas.create_line(*[value for p in app.curve for value in project(p)], fill=COLORS["path"], width=2, tags="static")
            canvas.tag_lower("static")

        # ovo je ista transformacija kao prije, svjetski_vrh = R * izvorni_vrh + p
        # svaki vrh transformiramo i projiciramo jednom, cak i kada ga dijeli vise bridova
        screen_vertices = [project(apply_frame(v, frame, position, model_scale)) for v in app.mesh.vertices]
        for item, trail in zip(self.model_items, self.trails):
            canvas.coords(item, *[value for index in trail for value in screen_vertices[index]])

        axes, labels, tangent_item, marker, header, title = self.overlay
        origin = project(position)
        for axis, item, label in zip(frame, axes, labels):
            end = project(add(position, mul(axis, 3.2)))
            canvas.coords(item, *origin, *end)
            canvas.coords(label, end[0] + 8, end[1])
            canvas.itemconfigure(item, state="normal" if show_axes else "hidden")
            canvas.itemconfigure(label, state="normal" if show_axes else "hidden")
        if norm(d1) > 1e-10:
            end = project(add(position, mul(unit(d1), tangent_length)))
            canvas.coords(tangent_item, *origin, *end)
            canvas.itemconfigure(tangent_item, state="normal")
        else:
            canvas.itemconfigure(tangent_item, state="hidden")
        x, y = origin
        canvas.coords(marker, x-3, y-3, x+3, y+3)
        canvas.coords(header, 0, 0, width, 27)
        canvas.itemconfigure(title, text={"axis_angle": "OS-KUT", "dcm": "DCM"}[method])
