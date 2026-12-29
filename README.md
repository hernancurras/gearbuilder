# GearBuilder

Parametric spur, helical and bevel gears, built two ways from the same parameters and the same consistency checks:

- **Python**: [`engranajes.py`](engranajes.py) writes a STEP file with [CadQuery](https://github.com/CadQuery/cadquery). No CAD program needed.
- **Autodesk Fusion**: three scripts in [`fusion/`](fusion) that show a dialog and add a native gear, driven by its own user parameters, to the open design. Run them as many times as you need.

*[Leer en español](README.es.md)*

## Gear types

| Spur | Helical |
|:---:|:---:|
| <img src="docs/images/spur.png" width="380" alt="Spur gear with straight teeth"> | <img src="docs/images/helical.png" width="380" alt="Single helical gear with right-hand teeth"> |
| `recto` · `EngranajeRecto` | `helicoidal` · `EngranajeHelicoidal` |
| **Double helical** | **Herringbone** |
| <img src="docs/images/double-helical.png" width="380" alt="Double helical gear with a central groove"> | <img src="docs/images/herringbone.png" width="380" alt="Herringbone gear with no central groove"> |
| `helicoidal` with 2 helices and a groove | `helicoidal` with 2 helices and no groove |
| **Straight bevel** | **Bevel pair** |
| <img src="docs/images/bevel.png" width="380" alt="Straight bevel gear with a hub"> | <img src="docs/images/bevel-pair.png" width="380" alt="24 and 36 tooth bevel gears meshing at 90 degrees"> |
| `conico` · `EngranajeConico` | Two `conico` gears with the tooth counts swapped |

Any of them can have a hub, a keyway and a set screw hole:

<img src="docs/images/hub-keyway-setscrew.png" width="380" alt="Spur gear with a hub, a keyway and a radial set screw hole">

All images are renders of models made with `engranajes.py`.

## Python

Command names, options and messages are in Spanish. The [parameter table](#parameters) has the translations.

```bash
pip install -r requirements.txt

# Spur
python engranajes.py recto --dientes 24 --modulo 1 --ancho 8 --eje 5

# Helical: positive angle = right hand, negative = left hand
python engranajes.py helicoidal --helice 20 --ancho 10 -o right.step
python engranajes.py helicoidal --helice -20 --ancho 10 -o left.step

# Double helical, then herringbone
python engranajes.py helicoidal --helice 30 --helices 2 --ranura 3 --ancho 16
python engranajes.py helicoidal --helice 30 --helices 2 --ancho 14

# Bevel pair: swap the two tooth counts to get the mate
python engranajes.py conico --dientes 24 --par 36 -o pinion.step
python engranajes.py conico --dientes 36 --par 24 -o gear.step

# Hub, keyway and set screw
python engranajes.py recto --ancho 8 --eje 6 --cubo 16 --cubo-largo 7 --chavetero 1 --prisionero 1
```

Add `-h` after a gear type to list its options, or `--solo-revisar` to print the sizes and warnings without writing a file. Double helical gears can take about half a minute.

It also works as a module:

```python
from engranajes import Conico

gear = Conico(dientes=24, par=36)
print(gear.avisos())        # list of warnings, in Spanish
gear.exportar("bevel.step")
```

## Autodesk Fusion

1. Download this repository and keep the `fusion` folder somewhere permanent.
2. In Fusion, open **Utilities > Add-Ins > Scripts and Add-Ins** (Shift + S).
3. Use **+** to add one gear's folder, such as `fusion/EngranajeRecto`.
4. Open the design that will hold the gears, then select the script and press **Run**.
5. Fill in the dialog. It shows the resulting diameters as you type, and says why if a size can't be built. Press **Crear** (Create).
6. Run it again, or run another gear's script, to add more gears.

### Several gears in one design

Each gear has a short name, such as `g1` or `corona`, which starts the name of all its parameters: `g1_dientes`, `g1_modulo` and so on. So each one can be changed on its own in **Modify > Change Parameters**.

To make meshing gears share a size, type the other gear's parameter instead of a number, in the dialog or later. With `g1_modulo` as the module of the second gear, changing `g1_modulo` updates both.

Each gear is a component with one body, placed next to the previous one. The body is named after its teeth and module, such as `Gear 24T 1.25M`. That name is set when the gear is created and doesn't change with the parameters. You position it with joints. In a design of type *Part*, which can't hold components, it is added as a body.

In the parameter list, names with `_c_`, such as `g1_c_rp`, are internal calculations. Names with `_av_` turn to 1 when something doesn't add up, and `g1_AVISOS` is the total.

> **Status:** the Fusion scripts are still being tested inside Fusion. So far they were checked against a simulator of its API, which rebuilt the shapes and compared them with the Python version. When a script finishes, it briefly changes the module and bore, checks that the model follows, and reports anything that didn't. If one fails, please open an issue with the message it shows.

## Parameters

Lengths are in mm and angles in degrees.

In Fusion, each name starts with the gear's short name, as in `g1_dientes`.

| Meaning | Python | Fusion | Default |
|---|---|---|---|
| Number of teeth | `--dientes` | `dientes` | 24 |
| Module (normal for helical, at the large end for bevel) | `--modulo` | `modulo` | 1 |
| Pressure angle | `--presion` | `ang_presion` | 20 |
| Tooth height, 0 = 2.25 × module | `--alto` | `alto_diente` | 0 |
| Backlash of the pair at the pitch circle, 0 = none | `--backlash` | `backlash` | 0 |
| Face width | `--ancho` | `ancho` | 5 (bevel 6; Fusion: spur 8, helical 10) |
| Bore diameter, from 1 mm | `--eje` | `eje_diam` | 5 |
| Hub diameter | `--cubo` | `cubo_diam` | 12 |
| Hub length, 0 = no hub (spur and helical) | `--cubo-largo` | `cubo_largo` | 0 (bevel 5) |
| Keyway, 1 = on | `--chavetero` | `chavetero` | 0 |
| Keyway width, 0 = from DIN 6885-1 | `--chavetero-ancho` | `chavetero_ancho` | 0 |
| Keyway depth in the hub, 0 = from DIN 6885-1 | `--chavetero-prof` | `chavetero_prof` | 0 |
| Set screw, 1 = on (needs a hub and a bore of 2 mm or more) | `--prisionero` | `prisionero` | 0 |
| Set screw size, 3 = M3, 0 = chosen from the bore | `--prisionero-medida` | `prisionero_diam` | 0 |
| **Helical:** helix angle, + right hand, - left hand | `--helice` | `ang_helice` | 20 |
| **Helical:** 1 = single, 2 = double | `--helices` | `helices` | 1 |
| **Helical:** central groove, 0 = herringbone | `--ranura` | `ranura` | 0 |
| **Bevel:** teeth on the mating gear | `--par` | `dientes_par` | 36 |
| **Bevel:** shaft angle | `--entre-ejes` | `ang_ejes` | 90 |

## Consistency checks

Both versions warn about:

- tooth height far from 2.25 × module, or thin tooth tips
- too few teeth, which undercuts the root
- too little material between the bore or keyway and the teeth
- low contact ratio, or low helix overlap
- face width outside the usual range
- backlash over 0.2 × module
- a non-standard pressure angle or keyway (DIN 6885-1 starts at 6 mm shafts)
- a hub or set screw that doesn't fit

Python also warns about non-standard modules and set screw sizes, and refuses combinations that can't be built. The Fusion dialog refuses them too, but later changes in the parameter list aren't checked that way: an impossible size shows up as a failed feature in the timeline.

## Limits

- **Backlash is 0 by default**, which leaves meshing gears no clearance, so set it before you make them. It is the total for the pair: each gear takes half, so give both the same value. A common starting point is 0.04 to 0.1 × module.
- Sizes are nominal, without tolerances.
- The set screw hole is drawn at tap drill size, without the thread.
- Two helical gears on parallel shafts need the same angle with opposite signs.
- Bevel gears are straight only: no spiral, Zerol or hypoid.
- The checks are rules of thumb. **Tooth, key and shaft strength is not calculated.** Have someone qualified review a design before you make or use it.

## License

[MIT](LICENSE)
