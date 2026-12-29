# Engranajes paramétricos: recto, helicoidal y cónico

*[Read in English](README.md)*

Dos maneras de generar los mismos engranajes, con los mismos parámetros y los mismos controles.

| Archivo | Para qué |
|---|---|
| `engranajes.py` | Genera los tres tipos en STEP, sin Fusion |
| `fusion/EngranajeRecto` | Crea el recto paramétrico dentro de Fusion |
| `fusion/EngranajeHelicoidal` | Crea el helicoidal, simple o doble |
| `fusion/EngranajeConico` | Crea el cónico recto |

## Tipos

| Recto | Helicoidal |
|:---:|:---:|
| <img src="docs/images/spur.png" width="380" alt="Engranaje recto"> | <img src="docs/images/helical.png" width="380" alt="Engranaje helicoidal simple"> |
| **Doble helicoidal** | **Espina de pescado** |
| <img src="docs/images/double-helical.png" width="380" alt="Engranaje doble helicoidal con ranura"> | <img src="docs/images/herringbone.png" width="380" alt="Engranaje espina de pescado"> |
| **Cónico recto** | **Par cónico** |
| <img src="docs/images/bevel.png" width="380" alt="Engranaje cónico recto"> | <img src="docs/images/bevel-pair.png" width="380" alt="Par cónico a 90 grados"> |

## Python

```
pip install cadquery
python engranajes.py recto --dientes 24 --modulo 1 --ancho 6 --eje 5
python engranajes.py helicoidal --helice -20 --ancho 10 -o izquierdo.step
python engranajes.py helicoidal --helice 30 --helices 2 --ranura 2 --ancho 24
python engranajes.py conico --dientes 24 --par 36 --prisionero 1
python engranajes.py conico -h
```

`-h` muestra todos los parámetros. `--solo-revisar` muestra medidas y avisos sin crear el archivo.
El helicoidal doble puede tardar cerca de medio minuto.

## Fusion

1. Descomprimir la carpeta en un lugar fijo.
2. En Fusion: **Utilidades > Complementos > Scripts y complementos** (Mayús + S).
3. Con el botón **+**, agregar la carpeta de un engranaje, por ejemplo `EngranajeRecto`.
4. Abrir el diseño donde van a ir los engranajes, elegir el script y pulsar **Ejecutar**.
5. Completar el cuadro. Muestra los diámetros a medida que se escribe, y si una medida no se puede construir dice por qué. Pulsar **Crear**.
6. Ejecutarlo de nuevo, o ejecutar otro de los scripts, para agregar más engranajes.

### Varios engranajes en un diseño

Cada engranaje tiene un nombre corto, como `g1` o `corona`, con el que empiezan todos sus parámetros: `g1_dientes`, `g1_modulo`, etc. Así se cambia cada uno por separado en **Modificar > Cambiar parámetros**.

Para que dos engranajes compartan una medida, se escribe el parámetro del otro en lugar de un número. Con `g1_modulo` como módulo del segundo, al cambiar `g1_modulo` cambian los dos.

Cada engranaje es un componente con un cuerpo. El cuerpo lleva sus dientes y su módulo en el nombre, como `Gear 24T 1.25M`; se pone al crearlo y no cambia con los parámetros. El engranaje queda al lado del anterior; la posición final se da con uniones. En un diseño de tipo *Part*, que no admite componentes, se agrega como cuerpo.

> **Estado:** los scripts todavía se están probando dentro de Fusion; hasta ahora se revisaron con un simulador de su API. Al terminar, cada script cambia un momento el módulo y el eje, comprueba que el modelo los siga y avisa si algo no respondió.

En la tabla de parámetros, los nombres con `_c_` son cálculos internos: no tocarlos. Los que llevan `_av_` valen 1 cuando algo no cierra, y `g1_AVISOS` da el total.

## Parámetros

En Fusion, cada nombre empieza con el nombre corto del engranaje, como `g1_dientes`.

| Python | Fusion | Qué es |
|---|---|---|
| `dientes` | `dientes` | Número de dientes |
| `modulo` | `modulo` | Módulo. Normal en el helicoidal; en el extremo grande en el cónico |
| `presion` | `ang_presion` | Ángulo de presión, 20° por defecto |
| `alto` | `alto_diente` | Alto del diente; 0 = 2,25 × módulo |
| `backlash` | `backlash` | Juego total del par sobre el primitivo; 0 = sin juego |
| `ancho` | `ancho` | Ancho del diente |
| `eje` | `eje_diam` | Diámetro del eje, desde 1 mm |
| `cubo`, `cubo-largo` | `cubo_diam`, `cubo_largo` | Cubo; largo 0 = sin cubo (recto y helicoidal) |
| `chavetero` | `chavetero` | 1 = sí, 0 = no |
| `chavetero-ancho`, `chavetero-prof` | `chavetero_ancho`, `chavetero_prof` | 0 = según DIN 6885-1 |
| `prisionero` | `prisionero` | 1 = sí, 0 = no. Pide cubo y un eje de 2 mm o más |
| `prisionero-medida` | `prisionero_diam` | 3 = M3; 0 = según el eje |
| `helice` | `ang_helice` | Helicoidal: + derecha, - izquierda |
| `helices`, `ranura` | `helices`, `ranura` | Helicoidal: 2 = doble; ranura 0 = espina de pescado |
| `par` | `dientes_par` | Cónico: dientes del otro engranaje |
| `entre-ejes` | `ang_ejes` | Cónico: ángulo entre ejes, 90° por defecto |

## A tener en cuenta

- Dos helicoidales de ejes paralelos necesitan el mismo ángulo con signo opuesto.
- El par del cónico se obtiene intercambiando `dientes` y `par` (en Fusion, `dientes_par`).
- **El juego (backlash) es 0 por defecto** y así los dientes no tienen holgura: hay que darle un valor antes
  de fabricar. Es el total del par y cada engranaje aporta la mitad, así que va el mismo valor en los dos.
  Un punto de partida habitual es de 0,04 a 0,1 × módulo.
- Las medidas son nominales, sin tolerancias.
- El agujero del prisionero lleva el diámetro de la broca; la rosca no está dibujada.
- Los controles son reglas prácticas, no un cálculo de resistencia. Alguien calificado
  debería revisar el diseño antes de fabricarlo o usarlo.
- Python y el cuadro de Fusion rechazan una combinación imposible. Si se la escribe después en la
  lista de parámetros, la operación queda marcada en rojo en la línea de tiempo.
