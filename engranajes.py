#!/usr/bin/env python3
"""Generador paramétrico de engranajes: recto, helicoidal y cónico recto.

Escribe un archivo STEP y revisa la coherencia entre las medidas.

Instalación:   pip install cadquery

Ejemplos:
    python engranajes.py recto      --dientes 24 --modulo 1 --ancho 5 --eje 5
    python engranajes.py helicoidal --dientes 24 --hélice 20 --ancho 10
    python engranajes.py helicoidal --hélice 30 --hélices 2 --ranura 2 --ancho 24
    python engranajes.py conico     --dientes 24 --par 36 --eje 5 --prisionero 1
    python engranajes.py conico -h        (lista de parámetros)

También se puede importar:
    from engranajes import Conico
    g = Conico(dientes=24, par=36)
    print(g.avisos()); g.exportar("conico.step")

Medidas en mm y grados. El STEP lleva medidas nominales: sin juego entre
dientes (salvo con --backlash), sin tolerancias y sin la rosca dibujada.
"""
import argparse
import math
import sys
from dataclasses import dataclass, fields, field

from math import sin, cos, tan, acos, asin, atan, atan2, sqrt, pi, radians, degrees

PUNTOS = 9  # puntos de cada flanco de evolvente

# Chavetas paralelas DIN 6885-1: (eje hasta, ancho, profundidad en el cubo)
CHAVETAS = [
    (8, 2, 1.0), (10, 3, 1.4), (12, 4, 1.8), (17, 5, 2.3), (22, 6, 2.8), (30, 8, 3.3),
    (38, 10, 3.3), (44, 12, 3.3), (50, 14, 3.8), (58, 16, 4.3), (65, 18, 4.4), (75, 20, 4.9),
    (85, 22, 5.4), (95, 25, 5.4), (110, 28, 6.4), (130, 32, 7.4), (150, 36, 8.4), (170, 40, 9.4),
    (200, 45, 10.4), (230, 50, 11.4), (260, 56, 12.4), (290, 63, 12.4), (330, 70, 14.4),
    (380, 80, 15.4), (440, 90, 17.4),
]
# Rosca métrica de paso grueso: medida y lo que se le resta para la broca
ROSCAS = [
    (1.6, 0.35), (2, 0.4), (2.5, 0.45), (3, 0.5), (4, 0.7), (5, 0.8), (6, 1.0), (8, 1.2),
    (10, 1.5), (12, 1.8), (16, 2.0), (20, 2.5), (24, 3.0),
]
MODULOS = [0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.125, 1.25, 1.375, 1.5, 1.75, 2, 2.25, 2.5, 2.75, 3,
           3.5, 4, 4.5, 5, 5.5, 6, 6.5, 7, 8, 9, 10, 11, 12]


def _p(defecto, ayuda, minimo, maximo):
    return field(default=defecto, metadata={"ayuda": ayuda, "min": minimo, "max": maximo})


def _raiz(px, py, lean, r_fondo, r_red):
    """Recta tangente al flanco, redondeo y fondo. Da centro y los dos puntos de tangencia."""
    dx, dy = cos(lean), sin(lean)
    nx, ny = sin(lean), -cos(lean)
    p = px * nx + py * ny
    largo = sqrt((r_fondo + r_red) ** 2 - (p + r_red) ** 2)
    cx, cy = largo * dx + (p + r_red) * nx, largo * dy + (p + r_red) * ny
    t1 = (largo * dx + p * nx, largo * dy + p * ny)
    k = r_fondo / (r_fondo + r_red)
    return (cx, cy), t1, (cx * k, cy * k)


def _girar(pt, a):
    return (pt[0] * cos(a) - pt[1] * sin(a), pt[0] * sin(a) + pt[1] * cos(a))


@dataclass
class _Engranaje:
    """Lo común a los tres: dientes, eje, cubo, chavetero y prisionero."""

    dientes: int = _p(24, "número de dientes", 6, 150)
    modulo: float = _p(1.0, "módulo en mm", 0.5, 12)
    presion: float = _p(20.0, "ángulo de presión en grados", 14.5, 30)
    alto: float = _p(0.0, "alto del diente; 0 = 2,25 × módulo", 0, 40)
    backlash: float = _p(0.0, "juego total del par sobre el primitivo; cada engranaje aporta la mitad", 0, 5)
    ancho: float = _p(5.0, "ancho del engranaje", 1, 200)
    eje: float = _p(5.0, "diámetro del eje interior", 1, 400)
    cubo: float = _p(12.0, "diámetro del cubo", 2, 600)
    cubo_largo: float = _p(0.0, "largo del cubo; 0 = sin cubo", 0, 200)
    chavetero: int = _p(0, "chavetero: 1 = sí, 0 = no", 0, 1)
    chavetero_ancho: float = _p(0.0, "ancho; 0 = según DIN 6885", 0, 100)
    chavetero_prof: float = _p(0.0, "profundidad en el cubo; 0 = según DIN 6885", 0, 20)
    prisionero: int = _p(0, "prisionero en el cubo: 1 = sí, 0 = no", 0, 1)
    prisionero_medida: float = _p(0.0, "medida en mm (3 = M3); 0 = según el eje", 0, 24)

    def __post_init__(self):
        for f in fields(self):
            v, m = getattr(self, f.name), f.metadata
            if not m["min"] <= v <= m["max"]:
                raise ValueError(f"{f.name} = {v}: tiene que estar entre {m['min']} y {m['max']}")
        self.a = radians(self.presion)
        self.h = self.alto or 2.25 * self.modulo
        self.cabeza = self.h / 2.25
        self.pie = self.h - self.cabeza
        self._perfil()
        self._fijacion()

    # --- eje, chavetero y prisionero -------------------------------------------------
    def _fijacion(self):
        fila = next((c for c in CHAVETAS if self.eje <= c[0]), CHAVETAS[-1])
        self.chav_norma = fila[1:]
        self.chav_w = self.chavetero_ancho or fila[1]
        self.chav_t = self.chavetero_prof or fila[2]
        self.chav_tope = self.eje / 2 + self.chav_t
        esquina = math.hypot(self.chav_tope, self.chav_w / 2)
        self.chav_pared = self.r_fondo_min - esquina
        self.chav_pared_cubo = self.r_cubo - esquina

        # Con ejes de menos de 2 mm, o sin cubo, no lleva prisionero
        self.pris_activo = bool(self.prisionero and self.eje >= 2 and self.cubo_largo > 0)
        pared = self.r_cubo - self.eje / 2
        lugar = max(1.6, min(0.75 * self.eje, 2 + 0.2 * self.eje, self.cubo_largo / 1.5, pared)) + 0.001
        self.pris_d = self.prisionero_medida or max(r[0] for r in ROSCAS if r[0] <= lugar)
        resta = next((r[1] for r in ROSCAS if self.pris_d <= r[0] + 0.0001), ROSCAS[-1][1])
        self.pris_broca = self.pris_d - resta
        self.pris_pared = pared

    def _avisos_comunes(self):
        av = []
        m = self.modulo
        if abs(self.h / m - 2.25) > 0.251:
            av.append(f"Alto del diente {self.h:.2f} mm: lo normal es 2,25 × módulo = {2.25 * m:.2f} mm")
        if self.punta < 0.25 * m:
            av.append(f"Espesor en la punta {self.punta:.2f} mm: debería ser de al menos {0.25 * m:.2f} mm")
        if self.backlash > 0.2 * m:
            av.append(f"Juego de {self.backlash:g} mm: es más de 0,2 × módulo")
        if min(abs(m - x) for x in MODULOS) > 0.001:
            av.append(f"Módulo {m:g} mm: no está en la serie normalizada")
        if min(abs(self.presion - x) for x in (14.5, 20, 25)) > 0.01:
            av.append(f"Ángulo de presión {self.presion:g}°: los usuales son 14,5°, 20° y 25°")
        if self.cubo_largo > 0:
            if self.r_cubo - self.eje / 2 < 0.25 * self.eje:
                av.append("Pared del cubo menor que 1/4 del eje")
            if self.cubo / 2 > self.r_cubo + 0.001:
                av.append(f"El cubo no entra: se limitó a {2 * self.r_cubo:.1f} mm de diámetro")
        if self.chavetero:
            if self.eje < 5.999 or self.eje > 440:
                av.append(f"Chavetero fuera de norma: DIN 6885 va de ejes de 6 a 440 mm, y este es de {self.eje:g} mm")
            elif abs(self.chav_w - self.chav_norma[0]) > 0.01 or abs(self.chav_t - self.chav_norma[1]) > 0.21:
                av.append("Chavetero distinto del que da DIN 6885 para este eje "
                          f"({self.chav_norma[0]:g} × {self.chav_norma[1]:g} mm)")
            if self.chav_pared < 1.6 * m or (self.cubo_largo > 0 and self.chav_pared_cubo < 0.2 * self.eje):
                av.append("Queda poco material sobre el chavetero")
        if self.prisionero and not self.pris_activo:
            av.append("Sin prisionero: hace falta un eje de 2 mm o más y un cubo")
        if self.pris_activo:
            d = self.pris_d
            if min(abs(d - r[0]) for r in ROSCAS) > 0.01:
                av.append(f"Prisionero de {d:g} mm: no es una medida normalizada")
            if d > max(0.75 * self.eje, 1.6) + 0.001:
                av.append(f"Prisionero M{d:g}: pasa de 3/4 del eje")
            if self.pris_pared < d - 0.001:
                av.append(f"Poca rosca para el prisionero: hay {self.pris_pared:.2f} mm y se piden {d:g} mm")
            if (self.cubo_largo - d) / 2 < 0.25 * d:
                av.append("El cubo es corto para el prisionero")
        return av

    def _contorno(self, cq, z, escala=1.0):
        """Contorno cerrado con todos los dientes; hay un diente sobre +X."""
        n, paso = self.dientes, 2 * pi / self.dientes
        aristas = []
        V = lambda pt, a: cq.Vector(*(escala * c for c in _girar(pt, a)), z)
        esp = lambda pt: (pt[0], -pt[1])
        P, (centro, t1, t2) = self.flanco, self.raiz
        f = self.r_fondo_perfil
        medio = lambda c, a, b, r: (lambda u: (c[0] + r * cos(u), c[1] + r * sin(u)))(
            (atan2(a[1] - c[1], a[0] - c[0]) % (2 * pi) + atan2(b[1] - c[1], b[0] - c[0]) % (2 * pi)) / 2)
        m_red = medio(centro, t1, t2, self.r_red)
        r_p = math.hypot(*P[-1])
        E = cq.Edge
        for i in range(n):
            a = (i + 0.5) * paso
            aristas += [
                E.makeSpline([V(esp(q), a) for q in reversed(P)]),
                E.makeLine(V(esp(P[0]), a), V(esp(t1), a)),
                E.makeThreePointArc(V(esp(t1), a), V(esp(m_red), a), V(esp(t2), a)),
                E.makeThreePointArc(V(esp(t2), a), V((f, 0), a), V(t2, a)),
                E.makeThreePointArc(V(t2, a), V(m_red, a), V(t1, a)),
                E.makeLine(V(t1, a), V(P[0], a)),
                E.makeSpline([V(q, a) for q in P]),
                E.makeThreePointArc(V(P[-1], a), V((r_p, 0), a + paso / 2), V(esp(P[-1]), a + paso)),
            ]
        return cq.Wire.assembleEdges(aristas)

    def _terminar(self, cq, cuerpo, z0, z1, z_pris):
        """Chavetero, prisionero y agujero del eje con sus chaflanes."""
        r = self.eje / 2
        if self.chavetero:
            cuerpo = cuerpo.cut(cq.Workplane("XY").workplane(offset=z0 - 1).center(self.chav_tope / 2, 0)
                                .rect(self.chav_tope, self.chav_w).extrude(z1 - z0 + 2))
        if self.pris_activo:
            cuerpo = cuerpo.cut(cq.Workplane("XZ").center(0, z_pris).circle(self.pris_broca / 2)
                                .extrude(self.r_cubo + 1))
        c = min(0.5, 0.05 * self.eje)
        e = 0.5
        corte = (cq.Workplane("XZ").polyline([(0, z0 - e), (r + c + e, z0 - e), (r, z0 + c), (r, z1 - c),
                                              (r + c + e, z1 + e), (0, z1 + e)]).close()
                 .revolve(360, (0, 0, 0), (0, 1, 0)))
        return cuerpo.cut(corte)

    def solido(self):
        """Construye el sólido con CadQuery."""
        try:
            import cadquery as cq
        except ImportError:
            raise SystemExit("Falta CadQuery. Instalalo con:  pip install cadquery")
        self._validar()
        s = self._construir(cq)
        partes = s.solids().vals()
        if len(partes) != 1 or not partes[0].isValid():
            raise RuntimeError(f"El modelo no dio un sólido único y válido ({len(partes)} piezas)")
        return s

    def _validar(self):
        if self.punta <= 0:
            raise ValueError("Los dientes terminan en filo antes de la punta: bajá el alto, el ángulo de presión o el juego")
        if self.r_red <= 0:
            raise ValueError("El fondo entre dientes se cierra: bajá el alto o subí los dientes")
        if self.eje / 2 >= self.r_fondo_min:
            raise ValueError(f"El eje corta los dientes: tiene que medir menos de {2 * self.r_fondo_min:.2f} mm")
        if self.r_cubo <= self.eje / 2 and self.cubo_largo > 0:
            raise ValueError("El cubo tiene que ser más grande que el eje")

    def exportar(self, archivo):
        import cadquery as cq
        cq.exporters.export(self.solido(), archivo)
        return archivo


@dataclass
class Recto(_Engranaje):
    """Engranaje recto de evolvente."""

    helice = 0.0
    helices = 1
    ranura = 0.0

    def _perfil(self):
        b = radians(self.helice)
        z = self.dientes
        self.m_t = self.modulo / cos(b)              # módulo y ángulo de presión en el plano del engranaje
        self.a_t = atan(tan(self.a) / cos(b))
        rp = self.r_primitivo = self.m_t * z / 2
        rb = self.r_base = rp * cos(self.a_t)
        self.r_punta = rp + self.cabeza
        rf = self.r_fondo_perfil = self.r_fondo_min = rp - self.pie
        self.r_cubo = min(self.cubo / 2, 0.98 * rf)
        inv = tan(self.a_t) - self.a_t
        self.hueco = lambda t: pi / (2 * z) + self.backlash / (4 * rp) - inv + t - atan(t)      # medio ángulo del hueco
        r0 = max(rb, rf + self.pie - self.cabeza)
        t0 = sqrt(max(0, (r0 / rb) ** 2 - 1))
        t1 = sqrt((self.r_punta / rb) ** 2 - 1)
        pto = lambda t: (rb * sqrt(1 + t * t) * cos(self.hueco(t)), rb * sqrt(1 + t * t) * sin(self.hueco(t)))
        self.flanco = [pto(t0 + (t1 - t0) * k / (PUNTOS - 1)) for k in range(PUNTOS)]
        lean = self.hueco(t0) + atan(t0)
        baja = (r0 - rf) / cos(atan(t0))
        self.r_red = min(0.25 * self.modulo, 0.7 * (self.flanco[0][1] - baja * sin(lean)), self.pie - self.cabeza)
        self.raiz = _raiz(*self.flanco[0], lean, rf, max(self.r_red, 1e-3))
        self.punta = 2 * self.r_punta * (pi / z - self.hueco(t1)) * cos(b)
        self.dientes_min = 2 * (self.cabeza / self.m_t) / sin(self.a_t) ** 2
        self.contacto = 2 * (min(rb * t1, 2 * rp * sin(self.a_t)) - rp * sin(self.a_t)) / (pi * self.m_t * cos(self.a_t))
        doble = self.helices == 2
        self.ranura_real = min(self.ranura, 0.8 * self.ancho) if doble else 0
        self.solape = (self.ancho - self.ranura_real) / self.helices * sin(abs(b)) / (pi * self.modulo)

    def avisos(self):
        av = self._avisos_comunes()
        if self.dientes < self.dientes_min - 0.2:
            av.append(f"Con {self.dientes} dientes el pie queda socavado: el mínimo es {self.dientes_min:.1f}")
        if self.r_fondo_min - self.eje / 2 < 1.2 * self.h:
            av.append(f"Poco material entre el eje y los dientes: hay {self.r_fondo_min - self.eje / 2:.2f} mm "
                      f"y se piden {1.2 * self.h:.2f} mm")
        if self.contacto + self.solape < 1.2:
            av.append(f"Relación de contacto {self.contacto + self.solape:.2f}: conviene 1,2 o más")
        if not 6 * self.modulo - 1e-9 <= self.ancho <= 16 * self.modulo + 1e-9:
            av.append(f"Ancho de {self.ancho / self.modulo:.1f} × módulo: lo habitual es de 6 a 16")
        return av

    def medidas(self):
        d = {"Diámetro primitivo": 2 * self.r_primitivo, "Diámetro exterior": 2 * self.r_punta,
             "Diámetro de fondo": 2 * self.r_fondo_min, "Diámetro base": 2 * self.r_base}
        return d

    def _construir(self, cq):
        b, B = radians(self.helice), self.ancho
        giro = lambda largo: degrees(largo * tan(b) / self.r_primitivo)
        plano = lambda: cq.Workplane("XY").add(self._contorno(cq, 0)).toPending()
        if abs(self.helice) < 1e-6:
            cuerpo = plano().extrude(B)
        elif self.helices == 1:
            cuerpo = plano().twistExtrude(B, giro(B))
        else:
            mitad = plano().twistExtrude(B / 2, giro(B / 2))
            cuerpo = mitad.union(mitad.mirror("XY")).translate((0, 0, B / 2))
        if self.ranura_real > 0:
            g, R = self.ranura_real, self.r_punta + 1
            cuerpo = cuerpo.cut(cq.Workplane("XY").workplane(offset=(B - g) / 2).circle(R)
                                .circle(self.r_fondo_min - 0.1 * self.modulo).extrude(g))
        if self.cubo_largo > 0:
            cuerpo = cuerpo.union(cq.Workplane("XY").workplane(offset=B / 2).circle(self.r_cubo)
                                  .extrude(B / 2 + self.cubo_largo))
        return self._terminar(cq, cuerpo, 0, B + self.cubo_largo, B + self.cubo_largo / 2)


@dataclass
class Helicoidal(Recto):
    """Engranaje helicoidal, simple o doble. El módulo y el ángulo de presión son los normales."""

    helice: float = _p(20.0, "ángulo de hélice en grados; + derecha, - izquierda", -45, 45)
    helices: int = _p(1, "1 = simple, 2 = doble enfrentada", 1, 2)
    ranura: float = _p(0.0, "ranura central del doble; 0 = espina de pescado", 0, 100)

    def avisos(self):
        av = super().avisos()
        if self.helice:
            tope = 30 if self.helices == 1 else 45
            if not 8 <= abs(self.helice) <= tope:
                av.append(f"Hélice de {self.helice:g}°: lo habitual es de 8° a {tope}°")
            if self.solape < 1:
                av.append(f"Solape de la hélice {self.solape:.2f}: conviene 1 o más (más ancho o más ángulo)")
            if self.helices == 2 and self.ranura > 0.3 * self.ancho:
                av.append("La ranura central ocupa más del 30 % del ancho")
        return av

    def medidas(self):
        return {**super().medidas(), "Módulo transversal": self.m_t,
                "Empuje axial (% de la fuerza)": 100 * tan(abs(radians(self.helice))) if self.helices == 1 else 0}


@dataclass
class Conico(_Engranaje):
    """Engranaje cónico recto. Para obtener el par, intercambiar dientes y par."""

    dientes: int = _p(24, "número de dientes", 10, 120)
    par: int = _p(36, "dientes del engranaje par", 10, 120)
    entre_ejes: float = _p(90.0, "ángulo entre ejes en grados", 30, 120)
    ancho: float = _p(6.0, "ancho del diente", 1, 200)
    cubo_largo: float = _p(5.0, "largo del cubo", 0.5, 200)

    def _perfil(self):
        s, z, m, a = radians(self.entre_ejes), self.dientes, self.modulo, self.a
        d = self.cono = atan2(sin(s), self.par / z + cos(s))
        self.cono_par = s - d
        rp = self.r_primitivo = m * z / 2
        R = self.dist_vertice = rp / sin(d)
        self.cono_punta = d + atan(self.cabeza / R)
        self.cono_fondo = d - atan(self.pie / R)
        k = self.chico = max(0.05, 1 - self.ancho / R)
        A = self.alt = R * cos(d)
        r_fondo = rp - self.pie * cos(d)
        self.r_fondo_min = k * r_fondo
        llanta = min(1.1 * self.h, 0.5 * r_fondo / cos(d))
        labio = min(0.5 * m * k, 0.4 * k * r_fondo / cos(d))
        self.r_atras = rp - (self.pie + llanta) * cos(d)
        self.montaje = A + (self.pie + llanta) * sin(d) + self.cubo_largo
        self.r_punta, self.a_punta = rp + self.cabeza * cos(d), A - self.cabeza * sin(d)
        self.r_frente = k * rp - (k * self.pie + labio) * cos(d)
        self.a_frente = k * A + (k * self.pie + labio) * sin(d)
        self.r_cubo = min(self.cubo / 2, 0.98 * self.r_atras)

        # Evolvente esférica, proyectada desde el vértice sobre el plano a la altura A
        db = asin(sin(d) * cos(a))
        rueda = lambda c: acos(min(1, cos(c) / cos(db)))
        inv = lambda t: t / sin(db) - atan(tan(t) / sin(db))
        hueco = self.hueco = lambda t: pi / (2 * z) + self.backlash / (4 * rp) - inv(rueda(d)) + inv(t)
        rad = lambda t: A * tan(acos(cos(db) * cos(t)))
        pto = lambda t: (rad(t) * cos(hueco(t)), rad(t) * sin(hueco(t)))
        t0 = rueda(max(db, d - atan(self.cabeza / R)))
        self.cono_corte = self.cono_punta + 0.05 * atan(self.cabeza / R)   # apenas más allá de la punta
        t1 = rueda(self.cono_corte)
        self.flanco = [pto(t0 + (t1 - t0) * i / (PUNTOS - 1)) for i in range(PUNTOS)]
        (x0, y0), (x1, y1) = pto(t0), pto(t0 + radians(0.05))
        lean = atan2(y1 - y0, x1 - x0)
        rf = self.r_fondo_perfil = A * tan(self.cono_fondo)
        self.r_red = min(0.25 * m, 0.7 * (y0 - (x0 - rf) * tan(lean)), 0.9 * (self.pie - self.cabeza))
        self.raiz = _raiz(x0, y0, lean, rf, max(self.r_red, 1e-3))
        self.punta = 2 * self.r_punta * (pi / z - hueco(rueda(self.cono_punta)))

        # Con los engranajes rectos equivalentes
        rv = [m * z / cos(d) / 2, m * self.par / cos(self.cono_par) / 2]
        largo = lambda r: min(sqrt((r + self.cabeza) ** 2 - (r * cos(a)) ** 2) - r * sin(a), (sum(rv) - r) * sin(a))
        self.contacto = (largo(rv[0]) + largo(rv[1])) / (pi * m * cos(a))
        zmin = 2 * self.cabeza / m / sin(a) ** 2
        self.dientes_min, self.par_min = zmin * cos(d), zmin * cos(self.cono_par)

    def _validar(self):
        super()._validar()
        if max(self.cono, self.cono_par) > radians(83):
            raise ValueError("Relación demasiado grande: el cono queda casi plano y no se puede construir")
        if self.ancho > 0.9 * self.dist_vertice:
            raise ValueError(f"El ancho casi llega al vértice: tiene que medir menos de {0.9 * self.dist_vertice:.1f} mm")

    def avisos(self):
        av = self._avisos_comunes()
        if max(self.cono, self.cono_par) > radians(81):
            av.append("Cono de más de 81°: el diente casi no tiene inclinación")
        if self.ancho > 0.3401 * self.dist_vertice or self.ancho > 10 * self.modulo:
            av.append(f"Ancho del diente {self.ancho:g} mm: no debería pasar de {self.dist_vertice / 3:.2f} mm "
                      f"(1/3 de la distancia al vértice) ni de {10 * self.modulo:g} mm")
        if self.dientes < self.dientes_min - 0.2:
            av.append(f"Con {self.dientes} dientes el pie queda socavado: el mínimo es {self.dientes_min:.1f}")
        if self.par < self.par_min - 0.2:
            av.append(f"Al par le faltan dientes: el mínimo es {self.par_min:.1f}")
        if self.r_fondo_min - self.eje / 2 < 0.8 * self.h:
            av.append("Poco material entre el eje y los dientes en el extremo chico")
        if self.contacto < 1.2:
            av.append(f"Relación de contacto {self.contacto:.2f}: conviene 1,2 o más")
        return av

    def medidas(self):
        return {"Diámetro primitivo": 2 * self.r_primitivo, "Diámetro exterior": 2 * self.r_punta,
                "Cono primitivo (°)": degrees(self.cono), "Cono del par (°)": degrees(self.cono_par),
                "Distancia de montaje": self.montaje, "Distancia al vértice": self.dist_vertice}

    def _construir(self, cq):
        M, k = self.montaje, self.chico
        cuerpo = (cq.Workplane("XZ").polyline([
            (0, 0), (self.r_cubo, 0), (self.r_cubo, self.cubo_largo), (self.r_atras, self.cubo_largo),
            (self.r_punta, M - self.a_punta), (k * self.r_punta, M - k * self.a_punta),
            (self.r_frente, M - self.a_frente), (0, M - self.a_frente)]).close()
            .revolve(360, (0, 0, 0), (0, 1, 0)))
        bajo, alto = M + 0.5 * self.modulo, 0.8 * k * self.a_punta      # alturas desde el vértice
        dientes = cq.Solid.makeLoft([self._contorno(cq, M - bajo, bajo / self.alt),
                                     self._contorno(cq, M - alto, alto / self.alt)], True)
        cuerpo = cuerpo.intersect(cq.Workplane(obj=dientes))
        return self._terminar(cq, cuerpo, 0, M - self.a_frente, self.cubo_largo / 2)


TIPOS = {"recto": Recto, "helicoidal": Helicoidal, "conico": Conico}
ACENTOS = {"modulo": "módulo", "presion": "presión", "helice": "hélice", "helices": "hélices"}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Genera engranajes en STEP y revisa sus medidas.")
    sub = ap.add_subparsers(dest="tipo", required=True)
    for nombre, clase in TIPOS.items():
        s = sub.add_parser(nombre, help=clase.__doc__, description=clase.__doc__)
        for f in fields(clase):
            op = f.name.replace("_", "-")
            nombres = ["--" + op] + (["--" + ACENTOS[op]] if op in ACENTOS else [])
            s.add_argument(*nombres, dest=f.name, type=int if isinstance(f.default, int) else float,
                           default=f.default, metavar="N",
                           help=f"{f.metadata['ayuda']} ({f.default:g})".replace("%", "%%"))
        s.add_argument("-o", "--salida", default=f"engranaje_{nombre}.step", help="archivo STEP")
        s.add_argument("--solo-revisar", action="store_true", help="revisa las medidas sin crear el archivo")
    ops = vars(ap.parse_args(argv))
    tipo, salida, solo = ops.pop("tipo"), ops.pop("salida"), ops.pop("solo_revisar")
    try:
        g = TIPOS[tipo](**ops)
        for nombre, v in g.medidas().items():
            print(f"  {nombre}: {v:.2f}")
        if g.pris_activo:
            print(f"  Prisionero: M{g.pris_d:g}, broca de {g.pris_broca:.2f} mm")
        avisos = g.avisos()
        print(f"Avisos: {len(avisos)}")
        for a in avisos:
            print("  -", a)
        if not solo:
            print("Archivo:", g.exportar(salida))
    except (ValueError, RuntimeError) as e:
        print("Error:", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
