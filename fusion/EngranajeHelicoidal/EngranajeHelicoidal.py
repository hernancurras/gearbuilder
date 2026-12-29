"""Engranaje helicoidal paramétrico para Autodesk Fusion.

Muestra un cuadro con las medidas y agrega el engranaje al diseño abierto, con sus propios parámetros. Se puede ejecutar
todas las veces que haga falta, por ejemplo para armar una caja reductora.
Las medidas se cambian en Modificar > Cambiar parámetros.
"""
import adsk.core
import adsk.fusion
import math
import os
import re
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
    """Un engranaje dentro del diseño abierto: su componente, su cuerpo y sus parámetros.

    Adentro los parámetros se escriben sin prefijo ('dientes'); en Fusion quedan como 'g1_dientes',
    así cada engranaje del mismo diseño tiene los suyos.
    """

    def __init__(self, d, tipo, prefijo, campos, valores):
        self.d, self.tipo, self.prefijo = d, tipo, prefijo
        self.campos, self.valores = campos, valores
        self.raiz = d.rootComponent
        self.nombres = set()
        self.croquis = []
        self.F = adsk.fusion.FeatureOperations
        self.ocurrencia = self.cuerpo = None
        self.solo = self.raiz.occurrences.count == 0 and self.raiz.bRepBodies.count == 0
        # Lo que el usuario haya movido a mano queda donde está
        if d.snapshots.hasPendingSnapshot:
            d.snapshots.add()
        # Lo oculto no participa en los cortes: se esconde el resto mientras se construye
        self.ocultos = [x for x in list(self.raiz.occurrences) + list(self.raiz.bRepBodies) if x.isLightBulbOn]
        for x in self.ocultos:
            x.isLightBulbOn = False
        try:
            self.ocurrencia = self.raiz.occurrences.addNewComponent(adsk.core.Matrix3D.create())
            self.c = self.ocurrencia.component
            self.c.name = '{} {}'.format(tipo, prefijo)
        except RuntimeError:
            self.c = self.raiz      # los diseños de tipo Part no admiten componentes: queda como cuerpo
        self.previas = 0 if self.ocurrencia else self.c.features.count

    def mostrar(self):
        for x in self.ocultos:
            x.isLightBulbOn = True
        self.ocultos = []

    def deshacer(self):
        """Si algo falla, no deja restos en el diseño del usuario."""
        cosas = [self.ocurrencia] if self.ocurrencia else self.operaciones()[::-1] + [q.s for q in self.croquis]
        ps = self.d.userParameters
        cosas += [ps.item(k) for k in range(ps.count) if ps.item(k).name.startswith(self.prefijo + '_')][::-1]
        for x in cosas:
            try:
                x.deleteMe()
            except RuntimeError:
                pass

    def recalcular(self):
        if self.solo:
            self.d.computeAll()
        else:
            adsk.doEvents()

    def operaciones(self):
        f = self.c.features
        return [f.item(k) for k in range(self.previas, f.count)]

    def ubicar(self):
        """Pone el engranaje al lado de lo que ya hay, sobre X."""
        borde = [x.boundingBox.maxPoint.x for x in list(self.raiz.occurrences) + list(self.raiz.bRepBodies)
                 if x != self.ocurrencia and not (self.ocurrencia is None and x == self.cuerpo) and x.boundingBox]
        if not borde:
            return
        m = adsk.core.Matrix3D.create()
        m.translation = adsk.core.Vector3D.create(max(borde) + self.num('c_r_punta') / 10 + 0.5, 0, 0)
        if self.ocurrencia:
            self.ocurrencia.transform2 = m
            if self.d.snapshots.hasPendingSnapshot:
                self.d.snapshots.add()
        else:
            cosas = adsk.core.ObjectCollection.create()
            cosas.add(self.cuerpo)
            ent = self.c.features.moveFeatures.createInput2(cosas)
            ent.defineAsFreeMove(m)
            self.c.features.moveFeatures.add(ent)

    # --- parámetros ---------------------------------------------------------
    def _n(self, expr):
        """Agrega el prefijo a los parámetros propios que aparecen en una expresión."""
        return re.sub(r'[A-Za-z_]\w*', lambda k: self.prefijo + '_' + k.group() if k.group() in self.nombres else k.group(), expr)

    def par(self, nombre, expr, nota='', unidad=''):
        e = self._n(str(expr))
        p = self.d.userParameters.add(self.prefijo + '_' + nombre, adsk.core.ValueInput.createByString(e), unidad, nota)
        if not p:
            raise RuntimeError('Fusion no aceptó el parámetro {} = {}'.format(nombre, e))
        self.nombres.add(nombre)
        return nombre

    def medidas(self):
        """Crea los parámetros que edita el usuario, con lo que puso en el cuadro."""
        for c in self.campos:
            expr, valor = self.valores[c.id]
            fijo = '{:.9g} {}'.format(valor, c.unidad).strip()
            nombre = self.prefijo + '_' + c.id
            if re.match(r'^[-+\d.,\s]+$', expr):
                expr = fijo
            # La expresión va tal cual, para poder escribir por ejemplo g1_modulo; si Fusion la entiende
            # distinto que el cuadro, queda el valor
            try:
                p = self.d.userParameters.add(nombre, adsk.core.ValueInput.createByString(expr), c.unidad, c.nota)
            except RuntimeError:
                p = None
            p = p or self.d.userParameters.add(nombre, adsk.core.ValueInput.createByString(fijo), c.unidad, c.nota)
            if not p:
                raise RuntimeError('Fusion no aceptó el parámetro {} = {}'.format(nombre, fijo))
            self.nombres.add(c.id)
            if abs(self.num(c.id + (' / 1 ' + c.unidad if c.unidad else ' * 1')) - valor) > 1e-6:
                p.expression = fijo

    def _par(self, nombre):
        return self.d.userParameters.itemByName(self.prefijo + '_' + nombre)

    def expr(self, nombre, expr):
        self._par(nombre).expression = self._n(expr)

    def num(self, expr):
        """Valor de una expresión sin unidades."""
        return self.d.unitsManager.evaluateExpression(self._n(expr), '')

    def val(self, expr):
        return adsk.core.ValueInput.createByString(self._n(expr))

    def mm(self, expr):
        return self.val('({}) * 1 mm'.format(expr))

    def crear(self, coleccion, ent, nombre):
        """Agrega una operación que solo toca el cuerpo de este engranaje."""
        if self.cuerpo:
            ent.participantBodies = [self.cuerpo]
        f = coleccion.add(ent)
        f.name = '{} {}'.format(nombre, self.prefijo)
        self.cuerpo = f.bodies.item(0)
        return f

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
        return self.crear(self.c.features.extrudeFeatures, ent, nombre)

    def revolver(self, s, op, nombre):
        ent = self.c.features.revolveFeatures.createInput(s.perfil(), self.c.zConstructionAxis, op)
        ent.setAngleExtent(False, self.val('360 deg'))
        return self.crear(self.c.features.revolveFeatures, ent, nombre)

    def plano(self, altura, nombre):
        ent = self.c.constructionPlanes.createInput()
        ent.setByOffset(self.c.xYConstructionPlane, self.mm(altura))
        p = self.c.constructionPlanes.add(ent)
        p.name = '{} {}'.format(nombre, self.prefijo)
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
        f.name = 'Todos los dientes ' + self.prefijo
        return f


class Croquis:
    """Croquis ligado a expresiones. (a, b) es (x, y), o (radio, altura) en el plano XZ.

    Primero se dibujan las curvas y después se acotan los puntos que ellas crearon: si se le pasan
    puntos ya acotados a un spline, Fusion los duplica y la curva queda suelta.
    """

    def __init__(self, modelo, plano, nombre, vertical=False):
        self.m = modelo
        self.s = modelo.c.sketches.add(plano)
        self.s.name = '{} {}'.format(nombre, modelo.prefijo)
        self.vertical = vertical
        # Si Fusion pone la altura en el eje horizontal del croquis, las cotas van cruzadas
        self.cruzado = abs(self.s.xDirection.x) < 0.5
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
        orienta = (O.HorizontalDimensionOrientation, O.VerticalDimensionOrientation)[eje ^ self.cruzado]
        g = p.geometry
        texto = adsk.core.Point3D.create(g.x * 1.05 + 0.3, g.y * 1.05 + 0.3, 0)
        cota = self.s.sketchDimensions.addDistanceDimension(desde, p, orienta, texto)
        cota.parameter.expression = self.m._n('abs({}) * 1 mm'.format(expr))
        return cota

    def fijar(self, p, a, b):
        """Liga un punto a sus dos expresiones. Las coordenadas repetidas se alinean en vez de acotarse."""
        self.puntos.append((p, a, b))
        o, G = self.s.originPoint, self.s.geometricConstraints
        for eje, e in enumerate((a, b)):
            alinear = (G.addVerticalPoints, G.addHorizontalPoints)[eje ^ self.cruzado]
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
            cota.parameter.expression = self.m._n('({}) * 1 mm'.format(radio))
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
        cota.parameter.expression = self.m._n('2 * ({}) * 1 mm'.format(radio))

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
    antes = {n: M._par(n).expression for n in ('modulo', 'eje_diam')}
    mal = []
    try:
        M._par('modulo').expression = '1.25 * ({})'.format(antes['modulo'])
        M._par('eje_diam').expression = '0.8 * ({})'.format(antes['eje_diam'])
        M.recalcular()
        mal += ['croquis "{}": {} puntos'.format(q.s.name, q.sueltos()) for q in M.croquis if q.sueltos()]
        mal += ['operación "{}"'.format(f.name) for f in M.operaciones()
                if f.healthState == adsk.fusion.FeatureHealthStates.ErrorFeatureHealthState]
    finally:
        for n, e in antes.items():
            M._par(n).expression = e
        M.recalcular()
    return mal


# ---------------------------------------------------------------------------
# Lo común a los tres engranajes
# ---------------------------------------------------------------------------
class Campo:
    """Una medida que edita el usuario: es un campo del cuadro y un parámetro de Fusion."""

    def __init__(self, id, etiqueta, inicial, unidad='', nota='', minimo=0, maximo=0, clase='medida', grupo=''):
        self.id, self.etiqueta, self.inicial, self.unidad = id, etiqueta, inicial, unidad
        self.nota, self.minimo, self.maximo, self.clase, self.grupo = nota or etiqueta, minimo, maximo, clase, grupo


def juego_habitual(v):
    return 'Juego habitual: {:.2f} a {:.2f} mm'.format(0.04 * v['modulo'], 0.1 * v['modulo'])


def campos_dientes(minimo, maximo, ancho):
    return [
        Campo('dientes', 'Número de dientes', 24, '', '', minimo, maximo, 'entero'),
        Campo('modulo', 'Módulo', 1, 'mm', 'Módulo (en el helicoidal, el normal; en el cónico, en el extremo grande)', 0.5, 12),
        Campo('ang_presion', 'Ángulo de presión', 20, 'deg', '', 14.5, 30),
        Campo('alto_diente', 'Alto del diente (0 = auto)', 0, 'mm', 'Alto del diente; 0 = 2,25 × módulo', 0, 40),
        Campo('backlash', 'Juego (backlash)', 0, 'mm', 'Juego total del par sobre el primitivo; cada engranaje aporta la mitad, '
              'así que va el mismo valor en los dos', 0, 5),
        Campo('ancho', 'Ancho', ancho, 'mm', 'Ancho del diente', 1, 200),
        Campo('eje_diam', 'Diámetro del eje', 5, 'mm', 'Diámetro del eje interior', 1, 400),
    ]


def campos_fijacion(cubo_largo, cubo_minimo):
    g = 'Cubo y fijación al eje'
    auto = '0 = según DIN 6885'
    return [
        Campo('cubo_diam', 'Diámetro del cubo', 12, 'mm', '', 2, 600, grupo=g),
        Campo('cubo_largo', 'Largo del cubo' + ('' if cubo_minimo else ' (0 = sin cubo)'), cubo_largo, 'mm', '', cubo_minimo, 200, grupo=g),
        Campo('chavetero', 'Chavetero', 0, '', 'Chavetero: 1 = sí, 0 = no', 0, 1, 'casilla', g),
        Campo('chavetero_ancho', 'Ancho de chaveta (0 = auto)', 0, 'mm', auto, 0, 100, grupo=g),
        Campo('chavetero_prof', 'Profundidad en el cubo (0 = auto)', 0, 'mm', 'Profundidad en el cubo; ' + auto, 0, 20, grupo=g),
        Campo('prisionero', 'Prisionero', 0, '', 'Prisionero en el cubo: 1 = sí, 0 = no. Pide eje de 2 mm o más, y cubo', 0, 1, 'casilla', g),
        Campo('prisionero_diam', 'Medida (3 = M3, 0 = auto)', 0, 'mm', '3 mm = M3; 0 = según el eje', 0, 24, grupo=g),
    ]


def base_comun(M):
    M.par('c_m', 'modulo / 1 mm', 'Los c_... son cálculos internos: no tocar')
    M.par('c_z', 'dientes * 1')
    M.par('c_ap', 'ang_presion / 1 rad')
    M.par('c_b', 'ancho / 1 mm')
    M.par('c_juego', 'backlash / 1 mm')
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
        ('av_juego', si_pasa('c_juego', '0.2 * c_m'), 'Juego de más de 0,2 × módulo'),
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


def diseno_abierto(app):
    """El diseño que está abierto, o uno nuevo si no hay ninguno."""
    d = adsk.fusion.Design.cast(app.activeProduct)
    if not d:
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        d = adsk.fusion.Design.cast(app.activeProduct)
        d.designType = adsk.fusion.DesignTypes.ParametricDesignType
    if d.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise ValueError('El diseño abierto no guarda historial. Activalo con clic derecho en el nombre del diseño '
                         '> Capturar historial de diseño, o abrí uno nuevo.')
    return d


def nombre_libre(d):
    k = 1
    while d.userParameters.itemByName('g{}_dientes'.format(k)):
        k += 1
    return 'g{}'.format(k)


VIVOS = []      # Fusion no guarda los manejadores de eventos: si no quedan acá, se pierden


def manejador(clase, accion, ui):
    class Manejador(clase):
        def __init__(self):
            super().__init__()

        def notify(self, args):
            try:
                accion(args)
            except Exception:
                ui.messageBox('Error en el cuadro de medidas:\n\n' + traceback.format_exc())
    m = Manejador()
    VIVOS.append(m)
    return m


class Cuadro:
    """Cuadro con las medidas del engranaje. Al aceptar, lo construye en el diseño abierto."""

    def __init__(self, tipo, clave, campos, resumen, construir):
        self.tipo, self.campos, self.resumen, self.construir = tipo, campos, resumen, construir
        self.id = 'gearbuilder_' + clave
        self.app = adsk.core.Application.get()
        self.ui = self.app.userInterface
        self.entradas = {}
        self.pedido = None

    def abrir(self):
        self.d = diseno_abierto(self.app)
        # Se construye después de cerrar el cuadro, en un evento propio
        self.app.unregisterCustomEvent(self.id)
        ev = self.app.registerCustomEvent(self.id)
        ev.add(manejador(adsk.core.CustomEventHandler, self.fabricar, self.ui))
        vieja = self.ui.commandDefinitions.itemById(self.id)
        if vieja:
            vieja.deleteMe()
        self.definicion = self.ui.commandDefinitions.addButtonDefinition(self.id, self.tipo, '')
        self.definicion.commandCreated.add(manejador(adsk.core.CommandCreatedEventHandler, self.armar, self.ui))
        self.definicion.execute()
        adsk.autoTerminate(False)

    def cerrar(self):
        self.app.unregisterCustomEvent(self.id)
        self.definicion.deleteMe()
        adsk.terminate()

    # --- el cuadro -----------------------------------------------------------
    def armar(self, args):
        cmd = args.command
        cmd.isExecutedWhenPreEmpted = False
        cmd.okButtonText = 'Crear'
        cmd.setDialogInitialSize(360, 760)
        ins = cmd.commandInputs
        dibujo = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'dibujo.png')
        if os.path.exists(dibujo):
            ins.addImageCommandInput('dibujo', '', dibujo).isFullWidth = True
        self.nombre = ins.addStringValueInput('nombre', 'Nombre corto', nombre_libre(self.d))
        self.nombre.tooltip = 'Prefijo de los parámetros de este engranaje, por ejemplo g1_modulo'
        grupos = {}
        for c in self.campos:
            donde = ins
            if c.grupo:
                if c.grupo not in grupos:
                    grupos[c.grupo] = ins.addGroupCommandInput('grupo{}'.format(len(grupos)), c.grupo)
                donde = grupos[c.grupo].children
            if c.clase == 'entero':
                e = donde.addIntegerSpinnerCommandInput(c.id, c.etiqueta, c.minimo, c.maximo, 1, c.inicial)
            elif c.clase == 'casilla':
                e = donde.addBoolValueInput(c.id, c.etiqueta, True, '', bool(c.inicial))
            else:
                e = donde.addValueInput(c.id, c.etiqueta, c.unidad, adsk.core.ValueInput.createByString(
                    '{:g} {}'.format(c.inicial, c.unidad)))
            e.tooltip = c.nota
            self.entradas[c.id] = e
        self.texto = ins.addTextBoxCommandInput('resultado', '', '', 6, True)
        cmd.inputChanged.add(manejador(adsk.core.InputChangedEventHandler, lambda a: self.actualizar(), self.ui))
        cmd.validateInputs.add(manejador(adsk.core.ValidateInputsEventHandler, self.validar, self.ui))
        cmd.execute.add(manejador(adsk.core.CommandEventHandler, self.aceptar, self.ui))
        cmd.destroy.add(manejador(adsk.core.CommandEventHandler, self.fin, self.ui))
        self.actualizar()

    def leer(self):
        """{id: (expresión, valor en mm o grados)}"""
        v = {}
        for c in self.campos:
            e = self.entradas[c.id]
            if c.clase in ('entero', 'casilla'):
                v[c.id] = (str(int(e.value)), int(e.value))
            else:       # la API da cm y radianes
                v[c.id] = (e.expression, e.value * 10 if c.unidad == 'mm' else math.degrees(e.value))
        return v

    def problema(self):
        """Por qué no se puede crear, o ''."""
        n = self.nombre.value.strip()
        if not re.match(r'^[A-Za-z][A-Za-z0-9]*$', n):
            return 'El nombre corto lleva solo letras sin acento y números, y empieza con una letra.'
        if self.d.userParameters.itemByName(n + '_dientes'):
            return 'Ya hay un engranaje llamado {} en este diseño.'.format(n)
        for c in self.campos:
            if c.clase == 'medida' and not self.entradas[c.id].isValidExpression:
                return '{}: no se entiende el valor.'.format(c.etiqueta)
        v = {k: x[1] for k, x in self.leer().items()}
        for c in self.campos:
            if not c.minimo - 1e-9 <= v[c.id] <= c.maximo + 1e-9:
                return '{}: tiene que estar entre {:g} y {:g} {}.'.format(c.etiqueta, c.minimo, c.maximo, c.unidad.replace('deg', 'grados'))
        self.numeros, mal = self.resumen(v)
        return mal

    def actualizar(self):
        for llave, hijos in (('chavetero', ('chavetero_ancho', 'chavetero_prof')), ('prisionero', ('prisionero_diam',))):
            for h in hijos:
                self.entradas[h].isEnabled = self.entradas[llave].value
        mal = self.problema()
        self.texto.formattedText = '<b>{}</b>'.format(mal) if mal else '<br/>'.join(self.numeros)

    def validar(self, args):
        args.areInputsValid = not self.problema()

    def aceptar(self, args):
        self.pedido = (self.nombre.value.strip(), self.leer())

    def fin(self, args):
        if self.pedido:
            self.app.fireCustomEvent(self.id)
        else:
            self.cerrar()

    # --- la construcción -------------------------------------------------------
    def fabricar(self, args):
        try:
            self.ui.messageBox(self.crear())
        except Exception:
            self.ui.messageBox('No se pudo crear el engranaje:\n\n' + traceback.format_exc())
        finally:
            self.cerrar()

    def crear(self):
        prefijo, valores = self.pedido
        M = Modelo(self.d, self.tipo, prefijo, self.campos, valores)
        try:
            M.medidas()
            notas = self.construir(M)
            malas = comprobar(M)
            M.cuerpo.name = 'Gear {:.0f}T {:g}M'.format(M.num('c_z'), round(M.num('c_m'), 4))     # Gear 24T 1.25M
        except Exception:
            M.deshacer()
            raise
        finally:
            M.mostrar()
        M.ubicar()
        self.app.activeViewport.fit()
        texto = '{} {p} listo.\n\nPara cambiarlo: Modificar > Cambiar parámetros, los que empiezan con {p}_.'.format(self.tipo, p=prefijo)
        texto += '\nLos {p}_c_... son cálculos internos. {p}_AVISOS cuenta lo que no cierra.'.format(p=prefijo)
        texto += '\nPara agregar otro engranaje, ejecutá de nuevo un script con este diseño abierto.'
        texto += '\n\nAvisos ahora: {}'.format(len(notas)) + ''.join('\n- ' + n for n in notas)
        if malas:
            texto += ('\n\nATENCIÓN: al cambiar las medidas, esto no las siguió:\n- ' + '\n- '.join(malas) +
                      '\nEl modelo está bien con las medidas actuales, pero no las cambies sin revisar.')
        else:
            texto += '\n\nComprobado: el modelo sigue los cambios de módulo y de eje.'
        return texto


def correr(tipo, clave, campos, resumen, construir):
    ui = None
    try:
        ui = adsk.core.Application.get().userInterface
        Cuadro(tipo, clave, campos, resumen, construir).abrir()
    except ValueError as e:
        ui.messageBox(str(e))
    except Exception:
        if ui:
            ui.messageBox('No se pudo abrir el cuadro de medidas:\n\n' + traceback.format_exc())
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
    M.par('c_hueco0', 'PI / (2 * c_z) + c_juego / (4 * c_rp) - ({} - c_at)'.format(tan('c_at')))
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


def resumen_cilindrico(v):
    """Medidas que se ven en el cuadro, y por qué no se puede construir ('' si se puede)."""
    b = math.radians(v.get('ang_helice', 0))
    cabeza = (v['alto_diente'] or 2.25 * v['modulo']) / 2.25
    d = v['modulo'] * v['dientes'] / math.cos(b)
    at = math.atan(math.tan(math.radians(v['ang_presion'])) / math.cos(b))
    punta, fondo = d + 2 * cabeza, d - 2.5 * cabeza
    t = math.sqrt(max(0, (punta / (d * math.cos(at))) ** 2 - 1))
    grosor = math.pi / 2 / v['dientes'] - v['backlash'] / (2 * d) + math.tan(at) - at - (t - math.atan(t))
    mal = ''
    if grosor <= 0:
        mal = 'Los dientes terminan en filo: bajá el alto, el ángulo de presión o el juego.'
    elif v['eje_diam'] >= fondo - 0.1:
        mal = 'El eje corta los dientes: tiene que medir menos de {:.1f} mm.'.format(fondo)
    elif v['cubo_largo'] > 0 and min(v['cubo_diam'], 0.98 * fondo) <= v['eje_diam'] + 0.1:
        mal = 'El cubo tiene que ser más grande que el eje.'
    return ['Diámetro primitivo: {:.2f} mm'.format(d), 'Diámetro exterior: {:.2f} mm'.format(punta),
            'Diámetro de fondo: {:.2f} mm'.format(fondo),
            'Distancia entre ejes: (primitivo + primitivo del par) / 2',
            juego_habitual(v)], mal


def helice(M, s, camino, sentido, nombre):
    """Corta un hueco girando a lo largo del camino; `sentido` guarda el signo que usa Fusion."""
    ent = M.c.features.sweepFeatures.createInput(s.perfil(), camino, M.F.CutFeatureOperation)
    ent.twistAngle = M.val('{} * c_giro * 1 rad'.format(sentido))
    return M.crear(M.c.features.sweepFeatures, ent, nombre)


def vacio(M, z, giro):
    """Mira si hay hueco en el lugar donde tiene que haberlo a la altura z, girado `giro` radianes."""
    hueco = math.atan2(M.num('c_y4'), M.num('c_x4'))
    ang = M.num('c_medio') + giro + math.copysign(0.8 * hueco, giro)
    r = math.hypot(M.num('c_x4'), M.num('c_y4'))
    p = adsk.core.Point3D.create(r * math.cos(ang) / 10, r * math.sin(ang) / 10, z / 10)
    donde = M.cuerpo.pointContainment(p)
    return donde == adsk.fusion.PointContainment.PointOutsidePointContainment


def construir(M):
    pedida = M._par('ang_helice').expression
    M._par('ang_helice').expression = '15 deg'       # para comprobar el sentido; al final vuelve la pedida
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
            M.recalcular()
            if not vacio(M, z, g_real):
                raise RuntimeError('No se pudo comprobar el sentido de la hélice')
    # En la doble, la mitad de abajo gira al revés que en la simple
    M.expr('c_sentido_b', '{:g} * (1 - 2 * c_doble)'.format(M.num('c_sentido_b')))
    M._par('ang_helice').expression = pedida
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


CAMPOS = campos_dientes(6, 150, 10) + [
    Campo('ang_helice', 'Ángulo de hélice (+ der., - izq.)', 20, 'deg', 'Ángulo de hélice: + derecha, - izquierda, 0 = recto', -45, 45),
    Campo('helices', 'Hélices (2 = doble)', 1, '', '1 = simple, 2 = doble enfrentada', 1, 2, 'entero'),
    Campo('ranura', 'Ranura central (solo doble)', 0, 'mm', 'Ranura central, solo con doble; 0 = espina de pescado', 0, 100),
] + campos_fijacion(0, 0)


def run(context):
    correr('Engranaje helicoidal', 'helicoidal', CAMPOS, resumen_cilindrico, construir)
