"""Engranaje helicoidal paramétrico para Autodesk Fusion.

Crea un diseño nuevo con parámetros de usuario. Después se cambian las medidas en
Modificar > Cambiar parámetros, y el modelo se actualiza solo.
"""
import adsk.core
import adsk.fusion
import math
import traceback

PUNTOS = 9          # puntos de cada flanco de evolvente
CERO = 0.000001

# ---------------------------------------------------------------------------
# Ayudas para escribir expresiones de Fusion. Por dentro todo va sin unidades
# (los mm como números y los ángulos en radianes), para que Fusion no mezcle.
# ---------------------------------------------------------------------------
def sen(x):  return 'sin(({}) * 1 rad)'.format(x)
def cos(x):  return 'cos(({}) * 1 rad)'.format(x)
def tan(x):  return 'tan(({}) * 1 rad)'.format(x)
def acos(x): return '(acos({}) / 1 rad)'.format(x)
def atan(x): return '(atan({}) / 1 rad)'.format(x)
def raiz2(x): return 'sqrt({})'.format(x)
def menor(a, *r): return a if not r else 'min({}; {})'.format(a, menor(*r))
def mayor(a, *r): return a if not r else 'max({}; {})'.format(a, mayor(*r))
def si_pasa(a, b):
    """1 si a > b, 0 si no."""
    return 'min(1; ceil(max(0; ({}) - ({}) - {:.6f})))'.format(a, b, CERO)
def elegir(cond, a, b):
    """a si cond vale 1, b si vale 0."""
    return '(({c}) * ({a}) + (1 - ({c})) * ({b}))'.format(c=cond, a=a, b=b)

CHAVETAS = [(8, 2, 1.0), (10, 3, 1.4), (12, 4, 1.8), (17, 5, 2.3), (22, 6, 2.8), (30, 8, 3.3),
            (38, 10, 3.3), (44, 12, 3.3), (50, 14, 3.8), (58, 16, 4.3), (65, 18, 4.4), (75, 20, 4.9),
            (85, 22, 5.4), (95, 25, 5.4), (110, 28, 6.4), (130, 32, 7.4), (150, 36, 8.4), (170, 40, 9.4),
            (200, 45, 10.4), (230, 50, 11.4), (260, 56, 12.4), (290, 63, 12.4), (330, 70, 14.4),
            (380, 80, 15.4), (440, 90, 17.4)]
ROSCAS = [(1.6, 0.35), (2, 0.4), (2.5, 0.45), (3, 0.5), (4, 0.7), (5, 0.8), (6, 1.0), (8, 1.2),
          (10, 1.5), (12, 1.8), (16, 2.0), (20, 2.5), (24, 3.0)]


class Modelo:
    """Diseño nuevo de Fusion con parámetros de usuario y operaciones ligadas a ellos."""

    def __init__(self, app, nombre):
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        self.d = adsk.fusion.Design.cast(app.activeProduct)
        self.d.designType = adsk.fusion.DesignTypes.ParametricDesignType
        self.c = self.d.rootComponent
        self.nombre = nombre
        self.croquis = []
        self.F = adsk.fusion.FeatureOperations

    # --- parámetros ---------------------------------------------------------
    def par(self, nombre, expr, nota='', unidad=''):
        p = self.d.userParameters.add(nombre, adsk.core.ValueInput.createByString(str(expr)), unidad, nota)
        if not p:
            raise RuntimeError('Fusion no aceptó el parámetro {} = {}'.format(nombre, expr))
        return nombre

    def expr(self, nombre, expr):
        self.d.userParameters.itemByName(nombre).expression = expr

    def num(self, expr):
        """Valor de una expresión sin unidades."""
        return self.d.unitsManager.evaluateExpression(expr, '')

    def val(self, expr):
        return adsk.core.ValueInput.createByString(expr)

    def mm(self, expr):
        return self.val('({}) * 1 mm'.format(expr))

    def tabla(self, nombre, x, tabla, col):
        """Valor de una columna según el tramo en que cae x; en partes, para no hacer una expresión larguísima."""
        partes = []
        pasos = ['{} * {:g}'.format(si_pasa(x, tabla[i][0]), round(tabla[i + 1][col] - tabla[i][col], 4))
                 for i in range(len(tabla) - 1) if tabla[i + 1][col] != tabla[i][col]]
        for i in range(0, len(pasos), 6):
            partes.append(self.par('{}_{}'.format(nombre, i // 6 + 1), ' + '.join(pasos[i:i + 6])))
        return self.par(nombre, ' + '.join(['{:g}'.format(tabla[0][col])] + partes))

    # --- operaciones --------------------------------------------------------
    def cilindro(self, nombre, radio, alto, op):
        s = Croquis(self, self.c.xYConstructionPlane, nombre)
        s.circulo(None, radio)
        return self.extruir(s, alto, op, nombre)

    def extruir(self, s, largo, op, nombre, hacia=None):
        """Extruye; con `hacia` = (x, y, z) elige el lado mirando la normal del croquis."""
        ent = self.c.features.extrudeFeatures.createInput(s.perfil(), op)
        lado = adsk.fusion.ExtentDirections.PositiveExtentDirection
        if hacia:
            n = s.s.xDirection.crossProduct(s.s.yDirection)
            if n.x * hacia[0] + n.y * hacia[1] + n.z * hacia[2] < 0:
                lado = adsk.fusion.ExtentDirections.NegativeExtentDirection
        ent.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(self.mm(largo)), lado)
        f = self.c.features.extrudeFeatures.add(ent)
        f.name = nombre
        return f

    def revolver(self, s, op, nombre):
        ent = self.c.features.revolveFeatures.createInput(s.perfil(), self.c.zConstructionAxis, op)
        ent.setAngleExtent(False, self.val('360 deg'))
        f = self.c.features.revolveFeatures.add(ent)
        f.name = nombre
        return f

    def plano(self, altura, nombre):
        ent = self.c.constructionPlanes.createInput()
        ent.setByOffset(self.c.xYConstructionPlane, self.mm(altura))
        p = self.c.constructionPlanes.add(ent)
        p.name = nombre
        p.isLightBulbOn = False
        return p

    def repetir(self, operaciones):
        cosas = adsk.core.ObjectCollection.create()
        for f in operaciones:
            cosas.add(f)
        ent = self.c.features.circularPatternFeatures.createInput(cosas, self.c.zConstructionAxis)
        ent.quantity = self.val('dientes')
        ent.totalAngle = self.val('360 deg')
        ent.isSymmetric = False
        f = self.c.features.circularPatternFeatures.add(ent)
        f.name = 'Todos los dientes'
        return f


class Croquis:
    """Croquis ligado a expresiones. (a, b) es (x, y), o (radio, altura) en el plano XZ.

    Primero se dibujan las curvas y después se acotan los puntos que ellas crearon: si se le pasan
    puntos ya acotados a un spline, Fusion los duplica y la curva queda suelta.
    """

    def __init__(self, modelo, plano, nombre, vertical=False):
        self.m = modelo
        self.s = modelo.c.sketches.add(plano)
        self.s.name = nombre
        self.vertical = vertical
        self.puntos = []        # (punto, a, b), para comprobar que sigan a los parámetros
        self.grupos = ({}, {})  # por eje: expresión -> primer punto que la usa
        modelo.croquis.append(self)

    def _aqui(self, a, b):
        if self.vertical:
            return self.s.modelToSketchSpace(adsk.core.Point3D.create(a / 10, 0, b / 10))
        return adsk.core.Point3D.create(a / 10, b / 10, 0)      # la API trabaja en cm

    def lugar(self, a, b):
        """Dónde va un punto, según el valor actual de sus expresiones."""
        return self._aqui(self.m.num(a), self.m.num(b))

    # --- restricciones ------------------------------------------------------
    @staticmethod
    def _probar(accion):
        """True si Fusion aceptó la restricción. Si ya estaba puesta, la rechaza por sobredefinida."""
        try:
            return accion() is not None
        except RuntimeError:
            return False

    def _cota(self, desde, p, eje, expr):
        O = adsk.fusion.DimensionOrientations
        orienta = (O.HorizontalDimensionOrientation, O.VerticalDimensionOrientation)[eje]
        g = p.geometry
        texto = adsk.core.Point3D.create(g.x * 1.05 + 0.3, g.y * 1.05 + 0.3, 0)
        cota = self.s.sketchDimensions.addDistanceDimension(desde, p, orienta, texto)
        cota.parameter.expression = 'abs({}) * 1 mm'.format(expr)
        return cota

    def fijar(self, p, a, b):
        """Liga un punto a sus dos expresiones. Las coordenadas repetidas se alinean en vez de acotarse."""
        self.puntos.append((p, a, b))
        o, G = self.s.originPoint, self.s.geometricConstraints
        for eje, e in enumerate((a, b)):
            alinear = (G.addVerticalPoints, G.addHorizontalPoints)[eje]
            grupo = self.grupos[eje]
            if e in grupo:
                q = grupo[e]
                self._probar(lambda: alinear(q, p))
                continue
            if abs(self.m.num(e)) < 1e-7:
                self._probar(lambda: alinear(o, p))
            elif not self._probar(lambda: self._cota(o, p, eje, e)):
                # Otra forma de decir lo mismo: la distancia a un punto que ya está ubicado
                for otra, q in grupo.items():
                    if abs(self.m.num('({}) - ({})'.format(e, otra))) > 1e-7 and self._probar(
                            lambda: self._cota(q, p, eje, '({}) - ({})'.format(e, otra))):
                        break
            grupo[e] = p

    def sueltos(self):
        """Cuántos puntos no están donde piden sus expresiones."""
        mal = 0
        for p, a, b in self.puntos:
            g, q = p.geometry, self.lugar(a, b)
            mal += math.hypot(g.x - q.x, g.y - q.y) > 1e-4
        return mal

    # --- dibujo ---------------------------------------------------------------
    def linea(self, p, q):
        return self.s.sketchCurves.sketchLines.addByTwoPoints(p, q)

    def arco(self, p, medio, q, radio):
        """`medio` son dos números (mm) por donde pasa; el radio queda acotado."""
        a = self.s.sketchCurves.sketchArcs.addByThreePoints(p, self._aqui(*medio), q)
        def acotar():
            cota = self.s.sketchDimensions.addRadialDimension(a, self._aqui(medio[0] + 1, medio[1] + 1))
            cota.parameter.expression = '({}) * 1 mm'.format(radio)
            return cota
        self._probar(acotar)
        return a

    def curva(self, puntos):
        """Spline por los puntos dados como expresiones. Devuelve los puntos que creó Fusion."""
        c = adsk.core.ObjectCollection.create()
        for a, b in puntos:
            c.add(self.lugar(a, b))
        fp = self.s.sketchCurves.sketchFittedSplines.add(c).fitPoints
        return [fp.item(k) for k in range(fp.count)]

    def circulo(self, centro, radio):
        k = self.s.sketchCurves.sketchCircles.addByCenterRadius(
            self.lugar(*centro) if centro else self.s.originPoint, self.m.num(radio) / 10)
        if centro:
            self.fijar(k.centerSketchPoint, *centro)
        t = k.centerSketchPoint.geometry
        cota = self.s.sketchDimensions.addDiameterDimension(k, adsk.core.Point3D.create(t.x + 1, t.y + 1, 0))
        cota.parameter.expression = '2 * ({}) * 1 mm'.format(radio)

    def poligono(self, puntos):
        o = self.s.originPoint
        def lugar(k):
            a, b = puntos[k]
            return o if abs(self.m.num(a)) < 1e-7 and abs(self.m.num(b)) < 1e-7 else self.lugar(a, b)
        primera = l = self.linea(lugar(0), lugar(1))
        ps = [l.startSketchPoint, l.endSketchPoint]
        for k in range(2, len(puntos)):
            l = self.linea(l.endSketchPoint, lugar(k))
            ps.append(l.endSketchPoint)
        self.linea(l.endSketchPoint, primera.startSketchPoint)
        for p, (a, b) in zip(ps, puntos):
            if lugar(puntos.index((a, b))) is o:
                self.grupos[0].setdefault(a, o)
                self.grupos[1].setdefault(b, o)
            else:
                self.fijar(p, a, b)

    def perfil(self):
        self.s.isVisible = False
        if self.s.profiles.count != 1:
            raise RuntimeError('El croquis "{}" dio {} perfiles en lugar de 1'.format(
                self.s.name, self.s.profiles.count))
        return self.s.profiles.item(0)


def comprobar(M):
    """Cambia las medidas un momento y mira que todo las siga. Devuelve lo que no respondió."""
    antes = {n: M.d.userParameters.itemByName(n).expression for n in ('modulo', 'eje_diam')}
    mal = []
    try:
        M.expr('modulo', '1.25 * ({})'.format(antes['modulo']))
        M.expr('eje_diam', '0.8 * ({})'.format(antes['eje_diam']))
        M.d.computeAll()
        mal += ['croquis "{}": {} puntos'.format(q.s.name, q.sueltos()) for q in M.croquis if q.sueltos()]
        mal += ['operación "{}"'.format(f.name) for f in M.c.features
                if f.healthState == adsk.fusion.FeatureHealthStates.ErrorFeatureHealthState]
    finally:
        for n, e in antes.items():
            M.expr(n, e)
        M.d.computeAll()
    return mal


# ---------------------------------------------------------------------------
# Lo común a los tres engranajes
# ---------------------------------------------------------------------------
def parametros_comunes(M, z, m, ancho, eje, cubo_largo, prisionero):
    M.par('dientes', z, 'Número de dientes')
    M.par('modulo', m, 'Módulo (en el helicoidal, el normal; en el cónico, en el extremo grande)', 'mm')
    M.par('ang_presion', '20 deg', 'Ángulo de presión', 'deg')
    M.par('alto_diente', '0 mm', 'Alto del diente; 0 = 2,25 × módulo', 'mm')
    M.par('ancho', ancho, 'Ancho del diente', 'mm')
    M.par('eje_diam', eje, 'Diámetro del eje interior', 'mm')
    M.par('cubo_diam', '12 mm', 'Diámetro del cubo', 'mm')
    M.par('cubo_largo', cubo_largo, 'Largo del cubo' + ('; 0 = sin cubo' if cubo_largo == '0 mm' else ''), 'mm')
    M.par('chavetero', 0, 'Chavetero: 1 = sí, 0 = no')
    M.par('chavetero_ancho', '0 mm', '0 = según DIN 6885', 'mm')
    M.par('chavetero_prof', '0 mm', 'Profundidad en el cubo; 0 = según DIN 6885', 'mm')
    M.par('prisionero', prisionero, 'Prisionero en el cubo: 1 = sí, 0 = no. Pide eje de 2 mm o más, y cubo')
    M.par('prisionero_diam', '0 mm', '3 mm = M3; 0 = según el eje', 'mm')


def base_comun(M):
    M.par('c_m', 'modulo / 1 mm', 'Los c_... son cálculos internos: no tocar')
    M.par('c_z', 'dientes * 1')
    M.par('c_ap', 'ang_presion / 1 rad')
    M.par('c_b', 'ancho / 1 mm')
    M.par('c_eje', 'eje_diam / 1 mm')
    M.par('c_cubo_l', 'cubo_largo / 1 mm')
    M.par('c_h', elegir(si_pasa('alto_diente / 1 mm', '0'), 'alto_diente / 1 mm', '2.25 * c_m'))
    M.par('c_cabeza', 'c_h / 2.25')
    M.par('c_pie', 'c_h - c_cabeza')


def fijacion(M):
    """Chavetero y prisionero. Usa c_r_cubo y c_r_fondo_min."""
    M.tabla('c_chav_wn', 'c_eje', CHAVETAS, 1)
    M.tabla('c_chav_tn', 'c_eje', CHAVETAS, 2)
    M.par('c_chav_w', elegir(si_pasa('chavetero_ancho / 1 mm', '0'), 'chavetero_ancho / 1 mm', 'c_chav_wn'))
    M.par('c_chav_t', elegir(si_pasa('chavetero_prof / 1 mm', '0'), 'chavetero_prof / 1 mm', 'c_chav_tn'))
    M.par('c_pris_si', 'prisionero * {} * {}'.format(si_pasa('c_eje', '1.9999'), si_pasa('c_cubo_l', '0')))
    M.par('c_pris_pared', 'c_r_cubo - c_eje / 2')
    M.par('c_pris_lugar', mayor('1.6', menor('0.75 * c_eje', '2 + 0.2 * c_eje', 'c_cubo_l / 1.5', 'c_pris_pared')) + ' + 0.001')
    saltos = [(ROSCAS[i + 1][0], ROSCAS[i][0]) for i in range(len(ROSCAS) - 1)] + [(1e9, 24)]
    M.tabla('c_pris_auto', 'c_pris_lugar', saltos, 1)
    M.par('c_pris_d', elegir(si_pasa('prisionero_diam / 1 mm', '0'), 'prisionero_diam / 1 mm', 'c_pris_auto'))
    M.tabla('c_pris_resta', 'c_pris_d', [(d + 0.0001, r) for d, r in ROSCAS], 1)
    M.par('c_pris_r', '(c_pris_d - c_pris_resta) / 2')


def redondeo(M, s, punta_x, punta_y, lean, r_fondo, baja_y):
    """Fondo del hueco: recta tangente al flanco, redondeo y arco de fondo. Prefijo s en los nombres."""
    M.par(s + 'red', mayor('0.001', menor('0.25 * c_m', '0.7 * ({})'.format(baja_y), '0.9999 * (c_pie - c_cabeza)')))
    M.par(s + 'p', '{} * {} - {} * {}'.format(punta_x, sen(lean), punta_y, cos(lean)))
    M.par(s + 'l', raiz2('({rf} + {s}red) * ({rf} + {s}red) - ({s}p + {s}red) * ({s}p + {s}red)'.format(rf=r_fondo, s=s)))
    M.par(s + 'cx', '{s}l * {c} + ({s}p + {s}red) * {n}'.format(s=s, c=cos(lean), n=sen(lean)))
    M.par(s + 'cy', '{s}l * {n} - ({s}p + {s}red) * {c}'.format(s=s, c=cos(lean), n=sen(lean)))
    M.par(s + 'ax', '{s}l * {c} + {s}p * {n}'.format(s=s, c=cos(lean), n=sen(lean)))
    M.par(s + 'ay', '{s}l * {n} - {s}p * {c}'.format(s=s, c=cos(lean), n=sen(lean)))
    M.par(s + 'bx', '{s}cx * {rf} / ({rf} + {s}red)'.format(s=s, rf=r_fondo))
    M.par(s + 'by', '{s}cy * {rf} / ({rf} + {s}red)'.format(s=s, rf=r_fondo))


def dibujar_hueco(M, plano, nombre, r_fondo, escala='1'):
    """Un hueco entre dientes, girado medio paso para que quede un diente sobre +X.

    Usa los puntos c_x0, c_y0 ... del flanco y los de `redondeo` (prefijo c_g).
    """
    s = Croquis(M, plano, nombre)
    giro = 'c_medio'
    def girado(x, y, lado):
        return ('{q} * (({x}) * {c} - {l} * ({y}) * {n})'.format(q=escala, x=x, y=y, l=lado, c=cos(giro), n=sen(giro)),
                '{q} * (({x}) * {n} + {l} * ({y}) * {c})'.format(q=escala, x=x, y=y, l=lado, c=cos(giro), n=sen(giro)))
    lados = {}
    u = PUNTOS - 1
    pendientes = []
    for l in ('1', '-1'):
        flanco = [girado('c_x%d' % k, 'c_y%d' % k, l) for k in range(PUNTOS)]
        a = girado('c_gax', 'c_gay', l)
        b = girado('c_gbx', 'c_gby', l)
        lejos = ('{} * 1.2 * c_r_lejos'.format(escala), flanco[u][1])
        ps = s.curva(flanco)
        pa = s.linea(ps[0], s.lugar(*a)).endSketchPoint
        pl = s.linea(ps[u], s.lugar(*lejos)).endSketchPoint
        # Punto medio del redondeo, solo para ubicar el arco
        cx, cy, r = M.num('c_gcx'), M.num('c_gcy'), M.num('c_gred')
        ang = [math.atan2(M.num('c_g%sy' % i) - cy, M.num('c_g%sx' % i) - cx) % (2 * math.pi) for i in 'ab']
        t = sum(ang) / 2
        mx, my = cx + r * math.cos(t), cy + r * math.sin(t)
        medio = [M.num(e) for e in girado('{:.9f}'.format(mx), '{:.9f}'.format(my), l)]
        arco = s.arco(pa, medio, s.lugar(*b), '{} * c_gred'.format(escala))
        # Según el sentido del arco, Fusion puede dar vuelta sus extremos: el nuevo es el que no es pa
        q = s.lugar(*b)
        pb = min((arco.startSketchPoint, arco.endSketchPoint),
                 key=lambda p: math.hypot(p.geometry.x - q.x, p.geometry.y - q.y))
        lados[l] = (pb, pl)
        pendientes += list(zip(ps, flanco)) + [(pa, a), (pb, b), (pl, lejos)]
    s.linea(lados['1'][1], lados['-1'][1])
    s.arco(lados['1'][0], [M.num(e) for e in girado(r_fondo, '0', '1')], lados['-1'][0], '{} * {}'.format(escala, r_fondo))
    for p, (a, b) in pendientes:
        s.fijar(p, a, b)
    return s


def terminar(M, z1, z_pris):
    """Chavetero, prisionero y agujero del eje, de z = 0 a z1.

    Apagados, los dos primeros cortes quedan dentro del agujero, que se hace al final.
    """
    s = Croquis(M, M.c.xYConstructionPlane, 'Chavetero')
    x = elegir('chavetero', 'c_eje / 2 + c_chav_t', '0.3 * c_eje')
    y = elegir('chavetero', 'c_chav_w / 2', '0.15 * c_eje')
    s.poligono([('0.2 * c_eje', '-1 * ' + y), (x, '-1 * ' + y), (x, y), ('0.2 * c_eje', y)])
    M.extruir(s, z1, M.F.CutFeatureOperation, 'Chavetero', (0, 0, 1))

    s = Croquis(M, M.c.xZConstructionPlane, 'Prisionero', vertical=True)
    s.circulo(('0', z_pris), elegir('c_pris_si', 'c_pris_r', menor('0.1 * c_eje', '0.2 * c_b')))
    M.extruir(s, elegir('c_pris_si', 'c_r_cubo + 1', '0.3 * c_eje'), M.F.CutFeatureOperation, 'Prisionero', (0, -1, 0))

    M.par('c_chaflan', menor('0.5', '0.05 * c_eje'))
    s = Croquis(M, M.c.xZConstructionPlane, 'Agujero del eje', vertical=True)
    r = 'c_eje / 2'
    s.poligono([('0', '-0.5'), (r + ' + c_chaflan + 0.5', '-0.5'), (r, 'c_chaflan'), (r, z1 + ' - c_chaflan'),
                (r + ' + c_chaflan + 0.5', z1 + ' + 0.5'), ('0', z1 + ' + 0.5')])
    M.revolver(s, M.F.CutFeatureOperation, 'Agujero del eje')


def avisos(M, lista):
    """Un parámetro av_... por control (1 = aviso) y el total. Siguen vivos al cambiar las medidas."""
    lista = lista + [
        ('av_alto', si_pasa('abs(c_h / c_m - 2.25)', '0.251'), 'Alto del diente lejos de 2,25 × módulo'),
        ('av_punta', si_pasa('0.25 * c_m', 'c_punta'), 'Diente muy fino en la punta'),
        ('av_presion', si_pasa(menor(*['abs(ang_presion / 1 deg - {})'.format(a) for a in ('14.5', '20', '25')]), '0.01'),
         'Ángulo de presión no usual (14,5°, 20° o 25°)'),
        ('av_chav_norma', 'chavetero * ' + mayor(si_pasa('5.999', 'c_eje'), si_pasa('c_eje', '440'),
                                                 si_pasa('abs(c_chav_w - c_chav_wn)', '0.01'),
                                                 si_pasa('abs(c_chav_t - c_chav_tn)', '0.21')),
         'Chavetero fuera de DIN 6885 (la norma empieza en ejes de 6 mm)'),
        ('av_chav_pared', 'chavetero * ' + si_pasa('1.6 * c_m', 'c_r_fondo_min - ' + raiz2(
            '(c_eje / 2 + c_chav_t) * (c_eje / 2 + c_chav_t) + c_chav_w * c_chav_w / 4')),
         'Poco material entre el chavetero y los dientes'),
        ('av_cubo', '{} * {}'.format(si_pasa('c_cubo_l', '0'), mayor(
            si_pasa('0.25 * c_eje', 'c_pris_pared'), si_pasa('cubo_diam / 2 mm', 'c_r_cubo + 0.001'))),
         'Pared del cubo fina, o cubo más grande de lo que entra'),
        ('av_pris', 'c_pris_si * ' + mayor(
            si_pasa('c_pris_d', mayor('0.75 * c_eje', '1.6') + ' + 0.001'), si_pasa('c_pris_d', 'c_pris_pared + 0.001'),
            si_pasa('0.25 * c_pris_d', '(c_cubo_l - c_pris_d) / 2')),
         'Prisionero grande para el eje o el cubo'),
        ('av_pris_no', 'prisionero * (1 - c_pris_si)', 'Prisionero pedido, pero falta cubo o el eje es de menos de 2 mm'),
    ]
    for nombre, e, nota in lista:
        M.par(nombre, e, 'Aviso: ' + nota)
    M.par('AVISOS', ' + '.join(a[0] for a in lista), 'Total de avisos; 0 = medidas coherentes')
    return [nota for nombre, _, nota in lista if M.num(nombre) > 0.5]


def revisar_antes(M):
    if M.num('c_punta') <= 0 or M.num('c_eje') / 2 >= M.num('c_r_fondo_min'):
        raise RuntimeError('Las medidas iniciales no dan un engranaje posible')


def correr(nombre, construir):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        M = Modelo(app, nombre)
        notas = construir(M)
        malas = comprobar(M)
        M.c.bRepBodies.item(0).name = nombre
        app.activeViewport.fit()
        texto = nombre + ' listo.\n\nPara cambiar medidas: Modificar > Cambiar parámetros.'
        texto += '\nLos que empiezan con c_ son cálculos internos. AVISOS cuenta lo que no cierra.'
        texto += '\n\nAvisos ahora: {}'.format(len(notas)) + ''.join('\n- ' + n for n in notas)
        if malas:
            texto += ('\n\nATENCIÓN: al cambiar las medidas, esto no las siguió:\n- ' + '\n- '.join(malas) +
                      '\nEl modelo está bien con las medidas actuales, pero no las cambies sin revisar.')
        else:
            texto += '\n\nComprobado: el modelo sigue los cambios de módulo y de eje.'
        ui.messageBox(texto)
    except Exception:
        if ui:
            ui.messageBox('No se pudo crear el engranaje:\n\n' + traceback.format_exc())
        else:
            raise


def calculos_cilindrico(M, helice):
    base_comun(M)
    M.par('c_hel', helice)
    M.par('c_mt', 'c_m / ' + cos('c_hel'), 'Módulo transversal')
    M.par('c_at', atan(tan('c_ap') + ' / ' + cos('c_hel')))
    M.par('c_medio', 'PI / c_z')
    M.par('c_rp', 'c_mt * c_z / 2', 'Radio primitivo, mm')
    M.par('c_rb', 'c_rp * ' + cos('c_at'), 'Radio base, mm')
    M.par('c_r_punta', 'c_rp + c_cabeza', 'Radio exterior, mm')
    M.par('c_r_fondo_min', 'c_rp - c_pie', 'Radio de fondo, mm')
    M.par('c_r_cubo', menor('cubo_diam / 2 mm', '0.98 * c_r_fondo_min'))
    M.par('c_hueco0', 'PI / (2 * c_z) - ({} - c_at)'.format(tan('c_at')))
    M.par('c_r0', mayor('c_rb', 'c_r_fondo_min + c_pie - c_cabeza'))
    rueda = lambda r: raiz2(mayor('0', '({r}) * ({r}) / (c_rb * c_rb) - 1'.format(r=r)))
    M.par('c_t0', rueda('c_r0'))
    M.par('c_t1', rueda('c_r_punta + 0.05 * c_m'))
    M.par('c_t_punta', rueda('c_r_punta'))
    M.par('c_r_lejos', 'c_r_punta + 0.05 * c_m')
    for k in range(PUNTOS):
        t = M.par('c_t_%d' % k, 'c_t0 + (c_t1 - c_t0) * {} / {}'.format(k, PUNTOS - 1))
        a = 'c_hueco0 + {t} - {at}'.format(t=t, at=atan(t))
        for eje, fn in (('x', cos), ('y', sen)):
            M.par('c_{}{}'.format(eje, k), 'c_rb * {} * {}'.format(raiz2('1 + {t} * {t}'.format(t=t)), fn(a)))
    M.par('c_lean', 'c_hueco0 + c_t0')
    M.par('c_baja', '(c_r0 - c_r_fondo_min) / ' + cos(atan('c_t0')))
    redondeo(M, 'c_g', 'c_x0', 'c_y0', 'c_lean', 'c_r_fondo_min', 'c_y0 - c_baja * ' + sen('c_lean'))
    M.par('c_punta', '2 * c_r_punta * (c_medio - (c_hueco0 + c_t_punta - {})) * {}'.format(atan('c_t_punta'), cos('c_hel')),
          'Espesor en la punta, mm')
    fijacion(M)
    revisar_antes(M)


def avisos_cilindrico(M, solape):
    contacto = '2 * ({} - c_rp * {s}) / (PI * c_mt * {c})'.format(
        menor('c_rb * c_t_punta', '2 * c_rp * ' + sen('c_at')), s=sen('c_at'), c=cos('c_at'))
    M.par('c_contacto', contacto + ' + ' + solape, 'Relación de contacto con un engranaje igual')
    M.par('c_zmin', '2 * c_cabeza / c_mt / ({s} * {s})'.format(s=sen('c_at')), 'Dientes mínimos sin socavado')
    return [
        ('av_dientes', si_pasa('c_zmin - 0.2', 'c_z'), 'Pocos dientes: el pie queda socavado'),
        ('av_eje', si_pasa('1.2 * c_h', 'c_r_fondo_min - c_eje / 2'), 'Poco material entre el eje y los dientes'),
        ('av_contacto', si_pasa('1.2', 'c_contacto'), 'Relación de contacto menor que 1,2'),
        ('av_ancho', mayor(si_pasa('6 * c_m', 'c_b'), si_pasa('c_b', '16 * c_m')), 'Ancho fuera de 6 a 16 × módulo'),
    ]


def disco(M):
    M.cilindro('Cubo', 'c_r_cubo', 'c_b + c_cubo_l', M.F.NewBodyFeatureOperation)
    M.cilindro('Disco', 'c_r_punta', 'c_b', M.F.JoinFeatureOperation)


def helice(M, s, camino, sentido, nombre):
    """Corta un hueco girando a lo largo del camino; `sentido` guarda el signo que usa Fusion."""
    ent = M.c.features.sweepFeatures.createInput(s.perfil(), camino, M.F.CutFeatureOperation)
    ent.twistAngle = M.val('{} * c_giro * 1 rad'.format(sentido))
    f = M.c.features.sweepFeatures.add(ent)
    f.name = nombre
    return f


def vacio(M, z, giro):
    """Mira si hay hueco en el lugar donde tiene que haberlo a la altura z, girado `giro` radianes."""
    hueco = math.atan2(M.num('c_y4'), M.num('c_x4'))
    ang = M.num('c_medio') + giro + math.copysign(0.8 * hueco, giro)
    r = math.hypot(M.num('c_x4'), M.num('c_y4'))
    p = adsk.core.Point3D.create(r * math.cos(ang) / 10, r * math.sin(ang) / 10, z / 10)
    donde = M.c.bRepBodies.item(0).pointContainment(p)
    return donde == adsk.fusion.PointContainment.PointOutsidePointContainment


def construir(M):
    parametros_comunes(M, 24, '1 mm', '5 mm', '5 mm', '0 mm', 0)
    M.par('ang_helice', '15 deg', 'Ángulo de hélice: + derecha, - izquierda, 0 = recto', 'deg')
    M.par('helices', 1, '1 = simple, 2 = doble enfrentada')
    M.par('ranura', '0 mm', 'Ranura central, solo con doble; 0 = espina de pescado', 'mm')
    calculos_cilindrico(M, 'ang_helice / 1 rad')
    M.par('c_doble', si_pasa('helices', '1'))
    M.par('c_pasada', 'c_b / 2 + 0.25 * c_m', 'Cada mitad, un poco más larga que el engranaje')
    M.par('c_giro', 'c_pasada * {} / c_rp'.format(tan('c_hel')))
    M.par('c_sentido_a', 1, 'Signo del giro hacia arriba, según Fusion')
    M.par('c_sentido_b', 1, 'Signo del giro hacia abajo, según Fusion')
    disco(M)

    # El hueco se dibuja en el medio del ancho, y desde ahí gira hacia arriba y hacia abajo
    s = dibujar_hueco(M, M.plano('c_b / 2', 'Medio del ancho'), 'Hueco entre dientes', 'c_r_fondo_min')
    g = Croquis(M, M.c.xZConstructionPlane, 'Caminos de la hélice', vertical=True)
    pm, pa, pb = ('0', 'c_b / 2'), ('0', 'c_b / 2 + c_pasada'), ('0', 'c_b / 2 - c_pasada')
    arriba = g.linea(g.lugar(*pm), g.lugar(*pa))
    abajo = g.linea(arriba.startSketchPoint, g.lugar(*pb))
    for p, e in ((arriba.startSketchPoint, pm), (arriba.endSketchPoint, pa), (abajo.endSketchPoint, pb)):
        g.fijar(p, *e)
    g.s.isVisible = False
    fa = helice(M, s, M.c.features.createPath(arriba, False), 'c_sentido_a', 'Hélice de arriba')
    fb = helice(M, s, M.c.features.createPath(abajo, False), 'c_sentido_b', 'Hélice de abajo')

    # Comprobación con 15° a derecha: si Fusion gira al revés, se invierte el signo
    giro = 0.9 * M.num('c_b / 2') * math.tan(math.radians(15)) / M.num('c_rp')
    for z, g_real, signo in ((0.95 * M.num('c_b'), giro, 'c_sentido_a'), (0.05 * M.num('c_b'), -giro, 'c_sentido_b')):
        if not vacio(M, z, g_real):
            M.expr(signo, '-1')
            M.d.computeAll()
            if not vacio(M, z, g_real):
                raise RuntimeError('No se pudo comprobar el sentido de la hélice')
    # En la doble, la mitad de abajo gira al revés que en la simple
    M.expr('c_sentido_b', '{:g} * (1 - 2 * c_doble)'.format(M.num('c_sentido_b')))
    M.expr('ang_helice', '20 deg')
    M.repetir([fa, fb])

    # Ranura central; apagada, queda dentro del agujero del eje
    M.par('c_ranura', 'c_doble * ' + menor('ranura / 1 mm', '0.8 * c_b'))
    M.par('c_ran_si', si_pasa('c_ranura', '0'))
    s = Croquis(M, M.c.xZConstructionPlane, 'Ranura central', vertical=True)
    r1 = elegir('c_ran_si', 'c_r_fondo_min - 0.1 * c_m', '0.2 * c_eje')
    r2 = elegir('c_ran_si', 'c_r_punta + 1', '0.3 * c_eje')
    g2 = elegir('c_ran_si', 'c_ranura / 2', '0.1 * c_b')
    z0, z1 = '(c_b / 2 - {})'.format(g2), '(c_b / 2 + {})'.format(g2)
    s.poligono([(r1, z0), (r2, z0), (r2, z1), (r1, z1)])
    M.revolver(s, M.F.CutFeatureOperation, 'Ranura central')

    terminar(M, '(c_b + c_cubo_l)', elegir('c_pris_si', 'c_b + c_cubo_l / 2', 'c_b / 4'))
    M.par('c_solape', '(c_b - c_ranura) / (1 + c_doble) * {} / (PI * c_m)'.format(sen('abs(c_hel)')), 'Solape de la hélice')
    con = si_pasa('abs(c_hel)', '0')
    grados = 'abs(c_hel) * 180 / PI'
    return avisos(M, avisos_cilindrico(M, 'c_solape') + [
        ('av_solape', '{} * {}'.format(con, si_pasa('1', 'c_solape')), 'Solape de la hélice menor que 1: más ancho o más ángulo'),
        ('av_helice', '{} * {}'.format(con, mayor(si_pasa('7.999', grados), si_pasa(grados, '30.001 + 15 * c_doble'))),
         'Hélice fuera de lo habitual (8° a 30°; doble, hasta 45°)'),
        ('av_ranura', si_pasa('c_ranura', '0.3 * c_b'), 'Ranura de más del 30 % del ancho'),
    ])


def run(context):
    correr('Engranaje helicoidal', construir)
