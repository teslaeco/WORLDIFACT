# WORLDIFACT Coast for Unreal Engine

A native Unreal Engine 5.8.4 C++ project. The player starts on a coastal road beside the Estuary GT. Walk to the beach to swim or dive, drive the coupe, board the solar shuttle at the station, or try the signal challenge. The lighthouse, coastline, coupe and shuttle use the authored geometry from WORLDIFACT. The sea surface moves at runtime.

## Start on Linux x86-64

Unpack the full project ZIP on the rendering machine. Set UE_ROOT to the extracted Unreal Engine installation and run these commands from the directory containing WorldifactCoast.uproject. A Vulkan-compatible GPU is required for the graphical session.

```bash
python3 Tools/verify_geometry.py
project="$(pwd)/WorldifactCoast.uproject"
"$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh" WorldifactCoastEditor Linux Development -Project="$project" -WaitMutex -NoUBA -NoUBALocal
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$project" -ExecutePythonScript="$(pwd)/Tools/prepare_materials.py" -unattended -vulkan
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$project" -game -vulkan -windowed -ResX=1280 -ResY=720
```

Opening the project in the editor and pressing Play uses the same game mode. The material preparation script imports and saves the scene, sky and water materials before first play. Its log reports WORLDIFACT_COAST_SKY_READY and WORLDIFACT_COAST_WATER_READY. Geometry loads from Content/Geometry at runtime. The project archive contains the data for all three models and their texture inputs. The Unreal Engine installation is obtained separately from Epic.

| Action | Keyboard and mouse | Standard gamepad |
|---|---|---|
| Walk, swim, steer | WASD | Left stick |
| Look | Mouse | Right stick |
| Enter or leave a vehicle | E | A |
| Dive or surface while swimming | Space | B |
| Send a pulse | Left mouse | X |
| Sprint on foot | Left Shift | Left stick press |
| Accelerate or brake | W / S | RT / LT |

## Models and materials

The geometry manifest records the source GLB and baked mesh SHA-256 checksums. The three assets contain 933,842 triangles. Each exported glTF primitive retains its UVs, normals, material index and vertex positions. The archive includes the runtime versions of the beach textures. The gallery links the higher-resolution authoring studies and separately downloadable models.

The beach texture set derives from *Aerial Beach 01* by Rob Tuytel, released under CC0 by Poly Haven. Vehicle surfaces, the geometry and the game code were prepared for WORLDIFACT. [Beach texture source](https://polyhaven.com/a/aerial_beach_01) · [Poly Haven license](https://polyhaven.com/license) · [WORLDIFACT gallery](https://worldifact.com/test-unreal-worldifact/).

The sky panorama is a runtime conversion of *Kloppenheim 03 Pure Sky*, by Greg Zaal and Jarod Guest, CC0. A continuous textured road crosses the headland. The scene recesses dune grass in road and rail corridors, retaining the source mesh. [Sky source](https://polyhaven.com/a/kloppenheim_03_puresky).
