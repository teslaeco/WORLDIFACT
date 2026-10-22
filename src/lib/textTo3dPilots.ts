/** Five owner-requested text-only quality pilots: form templates, never paid GPU submissions. */
export type TextTo3dPilot = { id: string; title: string; purpose: 'figurine' | 'game' | 'terrain' | 'object'; prompt: string }
export const TEXT_TO_3D_PILOTS: readonly TextTo3dPilot[] = Object.freeze([
  {
    "id": "earth",
    "title": "01 · Ziemia",
    "purpose": "object",
    "prompt": "Generate a geographically accurate 3D planet Earth as a full globe, not a flat disk. Correct outlines of Africa, Europe, Asia, the Americas, Australia, Oceania, Antarctica, Arctic ice and small islands; plausible ocean bathymetry, Alps/Himalaya relief, vegetation, deserts, translucent cloud shells and an extremely thin blue atmosphere. Separate clouds, ocean, terrain and polar snow layers. Natural sun shading, realistic specularity, no labels or artificial continents. Digital GAME-quality scene; preserve clear silhouettes and separable meshes, consistent metric scale, UVs, realistic PBR basecolor/roughness/metallic/normal maps where supported. Provide full-object, front, side and back inspection views. Do not invent final geometry/texture outputs or physical-manufacturing approval."
  },
  {
    "id": "dragon",
    "title": "02 · Smok",
    "purpose": "figurine",
    "prompt": "Model one full-body cinematic dragon with 4 anatomically plausible legs, 2 expansive membranous wings, realistic bony wing fingers, long muscular tail, horns, jaw, teeth and separate claws. Distinct toes and limbs, no melted or duplicate appendages. Dark emerald and charcoal scales with micro surface roughness, amber eyes, pale scars and weathered wing skin. Show complete silhouette and clear wing separation; physically plausible cast shadows. Digital GAME-quality scene; preserve clear silhouettes and separable meshes, consistent metric scale, UVs, realistic PBR basecolor/roughness/metallic/normal maps where supported. Provide full-object, front, side and back inspection views. Do not invent final geometry/texture outputs or physical-manufacturing approval."
  },
  {
    "id": "chess",
    "title": "03 · Szachownica LED 8×8",
    "purpose": "game",
    "prompt": "Build a complete playable premium 8×8 LED chessboard with EXACTLY 64 squares and EXACTLY 32 individual chess pieces. Each side has 8 pawns, 2 rooks, 2 knights, 2 bishops, one queen and one king, positioned in the standard starting arrangement; no extra figures. Chess pieces must be distinct, separate geometries. Satin black carbon, polished white ceramic, subtle green LED strips, realistic reflections and precise square scale. Digital GAME-quality scene; preserve clear silhouettes and separable meshes, consistent metric scale, UVs, realistic PBR basecolor/roughness/metallic/normal maps where supported. Provide full-object, front, side and back inspection views. Do not invent final geometry/texture outputs or physical-manufacturing approval."
  },
  {
    "id": "paris",
    "title": "04 · Paryski pokaz mody",
    "purpose": "game",
    "prompt": "Construct a miniaturized but realistic navigable 3D map of an outdoor Paris runway show: Parisian facades and the Eiffel Tower in the distance, walkable runway, audience seating, lighting towers, security and camera crew. Feature five distinct fictional adult runway models wearing different gowns, coats and high fashion, and a crowd of deliberately lower-detail guests. Keep every actor and prop on a separate mesh, no brand logos or duplicated fused figures. Digital GAME-quality scene; preserve clear silhouettes and separable meshes, consistent metric scale, UVs, realistic PBR basecolor/roughness/metallic/normal maps where supported. Provide full-object, front, side and back inspection views. Do not invent final geometry/texture outputs or physical-manufacturing approval."
  },
  {
    "id": "desert-solar",
    "title": "05 · Pustynia PV i gigantyczny wykop",
    "purpose": "terrain",
    "prompt": "Build a broad realistic desert 3D map. Several tracked excavators and articulated dump trucks dig a huge deep dry river channel/trench with stepped geological walls, ramps, displaced gravel and sand, clear machinery scale. Cover surrounding dunes and shallow depressions with leaf-shaped biomimetic photovoltaic collectors and conventional solar arrays; include panel cells, tilted frames, cabling and access paths. No floating solar leaves or impossible vehicle tracks. Digital GAME-quality scene; preserve clear silhouettes and separable meshes, consistent metric scale, UVs, realistic PBR basecolor/roughness/metallic/normal maps where supported. Provide full-object, front, side and back inspection views. Do not invent final geometry/texture outputs or physical-manufacturing approval."
  }
])
