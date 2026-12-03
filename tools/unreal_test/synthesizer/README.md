# SPLOT 37 · WORLDIFACT listening room

Open <https://worldifact.com/test-unreal-worldifact/listening-room/> in a current browser. Click **Włącz dźwięk** and play the instrument image. A desktop keyboard and polyphonic multi-touch are supported. The station uses two Web Audio oscillators per sounding note, an envelope, a low-pass filter, a dynamics compressor and a master gain stage. Its three patches, filter, release and level are adjustable. On narrow screens use the octave scroll buttons. The station makes no network calls and needs no sample pack.

The Blender instrument is a 37-note three-octave synthesizer with individual notched keys, contact hardware, a key-matrix PCB, pivot bushings and 37 wound return springs. It has 544 mesh nodes and 93,568 exported triangles. Each rotary encoder has a shaped knob and a modelled pointer. The end cheeks use an original packed sapele grain texture. The model serves as a visual and sound-design study. The digital synth runs in the browser; there is no engineering claim about the analogue electronics.

The listening room imports the established WORLDIFACT sampler, condenser microphone and monitor scene. It adds the new instrument to a second playing tier with perforated uprights, bracket struts, cable routing and rubber isolating feet. The combined exported GLB has 477,866 triangles. No external sample, model or image was imported from a third party.

- `instrument/splot-37.glb` and `.blend` contain the instrument alone.
- `instrument/views/` holds six cardinal and four elevated diagonal Cycles renders. The cover and top-down control surface are additional renders.
- `showroom/listening-room.glb`, `.blend` and `.png` contain the complete listening room.
- `station/` contains the standalone playable instrument.
- `verification.json` and `instrument/views.json` hold the measured geometry and image receipts.

The station maps the coordinates of the Blender orthographic top view to 37 touch targets. The keys have priority above the instrument image and the black keys above the white keys. The visual model is static. Import and runtime performance in Unreal remain to be tested.

For regeneration, run `build_synth.py` and `render_synth.py` in Blender 4.3.2. Run `build_showroom.py` with the original shop GLB present at `../music-assets/music-shop-scene.glb`. Structural and capture validation is implemented in `tools/unreal_test/evidence.py`.

The website ships image bytes separately. To run the local E2E tests against a full gallery staging directory, set `WORLDIFACT_GALLERY_ROOT` to that directory. Its `listening-room/instrument.jpg` is the original rendered playing surface.
