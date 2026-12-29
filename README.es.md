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
4. Elegirlo y pulsar **Ejecutar**. Crea un diseño nuevo.
5. Cambiar medidas en **Modificar > Cambiar parámetros**.
6. Guardar el diseño, o exportarlo como `.f3d` o `.step`. El script no hace falta otra vez.

> **Estado:** los scripts todavía se están probando dentro de Fusion; hasta ahora se revisaron con un simulador de su API. Al terminar, cada script cambia un momento el módulo y el eje, comprueba que el modelo los siga y avisa si algo no respondió.

En la tabla de parámetros:

- Los de arriba (`dientes`, `modulo`, `ancho`, `eje_diam`...) son los que se editan.
- Los que empiezan con `c_` son cálculos internos: no tocarlos.
- Los que empiezan con `av_` valen 1 cuando algo no cierra, y `AVISOS` da el total.

## Parámetros

| Python | Fusion | Qué es |
|---|---|---|
| `dientes` | `dientes` | Número de dientes |
| `modulo` | `modulo` | Módulo. Normal en el helicoidal; en el extremo grande en el cónico |
| `presion` | `ang_presion` | Ángulo de presión, 20° por defecto |
| `alto` | `alto_diente` | Alto del diente; 0 = 2,25 × módulo |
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
- Las medidas son nominales: no hay juego entre dientes ni tolerancias.
- El agujero del prisionero lleva el diámetro de la broca; la rosca no está dibujada.
- Los controles son reglas prácticas, no un cálculo de resistencia. Alguien calificado
  debería revisar el diseño antes de fabricarlo o usarlo.
- Fusion no frena una combinación imposible, por ejemplo un eje más grande que los dientes:
  la operación queda marcada en rojo en la línea de tiempo. Python la rechaza con un mensaje.
