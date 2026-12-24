from dataclasses import dataclass
from math import acos, cos, hypot, isfinite, pi, sin
from pathlib import Path
from typing import Sequence

# ovdje ucitavamo podatke i racunamo krivulju, derivacije, rotaciju i transformaciju vrhova


Vec = tuple[float, float, float]
Frame = tuple[Vec, Vec, Vec]
EPS = 1e-12 # provjera je li duljina vektora prakticki 0


def add(a: Vec, b: Vec):
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def sub(a: Vec, b: Vec):
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def mul(a: Vec, k: float):
    return a[0] * k, a[1] * k, a[2] * k


def dot(a: Vec, b: Vec):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vec, b: Vec):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def norm(a: Vec):
    return hypot(*a)


def unit(a: Vec):
    length = norm(a)
    if not isfinite(length) or length <= EPS:
        raise ValueError("Nulti ili neispravan vektor nema jedinični smjer.")
    return mul(a, 1.0 / length)

# pocetne osi bez zakreta (pocetne osi koje rotira os-kut, moze bit i rezervna
# orijentacija ili 3 referente osi ako je potreba)
def identity_frame():
    return (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)

# cuvamo geometriju za render kasnije
@dataclass
class Mesh:
    vertices: list[Vec] # koordinate vrhova
    faces: list[tuple[int, ...]] # koje vrhove pokazuje pojedina ploha
    edges: list[tuple[int, int]] # parovi indeksa za odredjivanje bridova


def load_points(path: str | Path):
    points = []
    for line_no, raw in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        parts = raw.split("#", 1)[0].split()
        if not parts:
            continue
        if len(parts) != 3:
            raise ValueError(f"Redak {line_no}: očekuju se tri koordinate x y z.")
        try:
            point = tuple(float(value) for value in parts)
        except ValueError as exc:
            raise ValueError(f"Redak {line_no}: neispravna koordinata.") from exc
        if not all(isfinite(value) for value in point):
            raise ValueError(f"Redak {line_no}: koordinate moraju biti konačni brojevi.")
        points.append(point)
    if len(points) < 4:
        raise ValueError("Za kubnu B-splajn krivulju trebaju barem četiri točke.")
    return points

# citamo oblik objekta
def load_obj(path: str | Path):
    vertices, faces = [], []
    for line_no, raw in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        parts = raw.split("#", 1)[0].split()
        if not parts:
            continue
        try:
            if parts[0] == "v":
                if len(parts) < 4:
                    raise ValueError("vrh mora imati x, y i z")
                vertex = tuple(float(value) for value in parts[1:4])
                if not all(isfinite(value) for value in vertex):
                    raise ValueError("koordinate moraju biti konačni brojevi")
                vertices.append(vertex)
            elif parts[0] == "f":
                if len(parts) < 4:
                    raise ValueError("ploha mora imati barem tri vrha")
                face = []
                for token in parts[1:]:
                    # sta ako imamo vrh, teksturu, normalu... nama za zicani prikaz treba samo vrh
                    # za v/vt/vn i v//vn potreban je samo prvi indeks
                    index = int(token.split("/", 1)[0])
                    if index == 0:
                        raise ValueError("OBJ indeksi počinju od 1, ne od 0")
                    index = index - 1 if index > 0 else len(vertices) + index
                    if not 0 <= index < len(vertices):
                        raise ValueError("indeks se ne odnosi na prethodno učitani vrh")
                    face.append(index)
                faces.append(tuple(face))
        except ValueError as exc:
            raise ValueError(f"OBJ redak {line_no}: {exc}") from exc
    if not vertices or not faces:
        raise ValueError("OBJ mora sadržavati vrhove (v) i plohe (f).")

    # svaki rub spremamo jedanput, neovisno o smjeru obilaska plohe
    edge_set = set()
    for face in faces:
        for a, b in zip(face, face[1:] + face[:1]):
            if a != b:
                edge_set.add(tuple(sorted((a, b))))
    return Mesh(vertices, faces, sorted(edge_set))


def normalize_mesh(mesh: Mesh, extent: float = 3.0):
    # centrira omedjujucu kutiju i zadaje duljinu njene najdulje stranice
    # uniformno skalira model, ovo je samo priprema za render
    if not mesh.vertices or not isfinite(extent) or extent <= 0:
        raise ValueError("Model mora imati vrhove, a željena veličina mora biti pozitivna.")
    # min x,y,z
    lo = tuple(min(v[k] for v in mesh.vertices) for k in range(3))
    # max x,y,z
    hi = tuple(max(v[k] for v in mesh.vertices) for k in range(3))
    # sredina kutije
    center = mul(add(lo, hi), 0.5)
    # najdulja stranica kutije
    span = max(hi[k] - lo[k] for k in range(3))
    if span <= EPS:
        raise ValueError("Model nema prostorni raspon.")
    # prvo oduzmemo srediste pa sve koordinate mnozimo istim faktorom (cuvamo proporcije)
    vertices = [mul(sub(v, center), extent / span) for v in mesh.vertices]
    return Mesh(vertices, list(mesh.faces), list(mesh.edges))
    # tijekom animacije su "izvorni, lokalni" vrhovi zapravo ovi,spremljeni u self.mesh.vertices
    # oni se ne prepisuju rezultatima rotacije


def spline_segment(points4: Sequence[Vec], t: float):
    # imamo cetiri odabrane tocke
    # ovdje racunamo p(t) pomocu b-ova, prvu i drugu derivaciju isto
    if len(points4) != 4 or not isfinite(t) or not 0 <= t <= 1:
        raise ValueError("Segment traži četiri točke i parametar t između 0 i 1.")
    # ovo je razvijeni oblik matricnih formula
    b = ((1-t)**3 / 6, (3*t**3-6*t*t+4) / 6,
         (-3*t**3+3*t*t+3*t+1) / 6, t**3 / 6)
    db = (-(1-t)**2 / 2, (3*t*t-4*t) / 2,
          (-3*t*t+2*t+1) / 2, t*t / 2)
    ddb = (1-t, 3*t-2, 1-3*t, t)

    def weighted_sum(weights: Sequence[float]):
        value = (0.0, 0.0, 0.0)
        for weight, point in zip(weights, points4):
            value = add(value, mul(point, weight))
        return value

    # polozaj, tangenta i promjena tangente
    return weighted_sum(b), weighted_sum(db), weighted_sum(ddb)


def spline_at(points: Sequence[Vec], q: float):
    # ovdje biramo segmenent (od q biramo cetiri tocke i lokalni t)
    segments = len(points) - 3
    if segments < 1 or not isfinite(q) or not 0 <= q <= segments:
        raise ValueError("Parametar q mora biti između 0 i broja segmenata N-3.")
    # na kraju putanje mozemo imat q=9 ali indeksi su od 0 do 8
    index = min(int(q), segments - 1)
    return spline_segment(points[index:index+4], q - index)


def axis_angle(source: Vec, target: Vec):
    # najkraca rotacija od s do e (kut u radijanima)
    # os iz vektorskog, kut iz skalarnog produkta
    s, e = unit(source), unit(target)
    axis = cross(s, e)
    cosine = max(-1.0, min(1.0, dot(s, e)))
    if norm(axis) > EPS:
        return unit(axis), acos(cosine)
    if cosine >= 0:
        return (1.0, 0.0, 0.0), 0.0  # jednaki smjerovi => identitet, os je nebitna
    # suprotni smjerovi => izaberi neku os okomitu na pocetni smjer
    # zapravo biramo onu koja je najmanje poravnata sa s pa njen vektorski produkt sa s daje sigurnu okomicu
    reference = min(identity_frame(), key=lambda v: abs(dot(s, v)))
    return unit(cross(s, reference)), pi


def rodrigues(v: Vec, axis: Vec, angle: float):
    # intuitivno... v rastavljamo na dio uz os rotacije i dio okomit na os rotacije
    # dio uz os ce ostat isti, a okomiti dio se okrece u ravnini oko osi
    # rotiramo v oko zadane osi za radijane (nece promijeniti izvorni vektor)
    # ovo je ona cudna formula... v * cos(alfa) + (k x v) * sin(alfa) + k * (k * v) * (1 - cos(alfa))
    k = unit(axis) # jedinicna os rotacije
    c, s = cos(angle), sin(angle)
    return add(add(mul(v, c), mul(cross(k, v), s)), mul(k, dot(k, v) * (1-c)))


def axis_angle_frame(tangent: Vec):
    # odredimo i primijenimo orijentaciju os-kut (rotiramo pocetne x,y,z pomocu os-kuta)
    # najprije pronadjemo rotaciju koja pocetni nos +z usmjerava uz tangentu
    axis, angle = axis_angle((0.0, 0.0, 1.0), tangent)
    x, y, z = identity_frame()
    # onda istom tom rotacijom zakrenemo sve tri pocetne osi
    return rodrigues(x, axis, angle), rodrigues(y, axis, angle), rodrigues(z, axis, angle)
    # to je dovoljno za cijeli model jer svaki lokalni vrh mozemo
    # rastavit na korake po tim osima (isti okvir na sve vrhove primjena...)


def dcm_frame(d1: Vec, d2: Vec):
    # odredimo i primijenimo orijentaciju dcm (ovdje racunamo samo okvir isto, kasnije ce vrhove transformirat apply frame)

    # vraca stupce u,v,w => lokalni +z prelazi u tangentu w
    w = unit(d1)
    turn = cross(w, d2) # smjer okomit na ravninu u kojoj se putanja lokalno savija
    if norm(turn) <= EPS * max(1.0, norm(d2)):
        # za ravni dio biramo rezervnu os da nije paralelna sa w,
        # ali ne znamo hocemo li imati glatki roll na infleksiji
        reference = min(identity_frame(), key=lambda v: abs(dot(w, v)))
        turn = cross(w, reference)
    u = unit(turn) # nova lokalna x os
    v = unit(cross(w, u)) # iz dviju poznatih osi gradimo trecu, novu lokalnu y os
    return u, v, w

# ovo poziva redraw
def frame_for(d1: Vec, d2: Vec, method: str, previous: Frame | None = None):
    # kod nulte tangente sacuvamo prethodni okvir, ili pocetni ako ga jos nema
    if method not in ("axis_angle", "dcm", "none"):
        raise ValueError(f"Nepoznata metoda orijentacije: {method}")
    if method == "none":
        return identity_frame() # pocetne osi
    if norm(d1) <= EPS: # ako je tangenta nula nemamo smjer napredovanja pa cuvamo proslu orijentaciju
        return previous if previous is not None else identity_frame()
    return axis_angle_frame(d1) if method == "axis_angle" else dcm_frame(d1, d2)

# jedan vrh ima tri razlicita opisa: lokalni polozaj (krilo u odnosu na sredinu aviona),
# svjetski polozaj (di je krilo kad postavimo avion i zaokrenemo ga na putanji) i
# polozaj na ekranu (na kojem pikselu vidimo to krilo iz odabranog pogleda)
# lokalni vrh prolazi ovdje i postaje svjetski pa ide u projektiranje

def apply_frame(vertex: Vec, frame: Frame, position: Vec, scale: float = 1.0):
    # transformiramo model (iz lokalnih koordinata u svjetske, rotacijom pa pomakom)
    x_axis, y_axis, z_axis = frame
    rotated = add(add(mul(x_axis, vertex[0]), mul(y_axis, vertex[1])), mul(z_axis, vertex[2]))
    # rotiranom skaliranom vrhu dodamo polozaj cije3log modela
    return add(position, mul(rotated, scale))
