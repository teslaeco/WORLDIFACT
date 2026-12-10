"""Round-trip legacy local files through the routed account UI in isolated Chromium."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import tempfile
from urllib.parse import urlparse
import uuid

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[2]
TOWER = Path("world-assets/giant-building/terrace-tower-e7e96cc3.glb")
BLUEPRINT = {
    "version": 1, "title": "Portable coastal station", "biome": "ocean",
    "objects": [
        {"id": "beacon", "name": "Coastal light", "kind": "sculpture", "x": -3, "z": 7,
         "scale": 2, "rotation": 45, "color": "#c04337"},
        {"id": "array", "name": "Collector", "kind": "solar-array", "x": 4, "z": -5,
         "scale": 1.5, "rotation": 90, "color": "#486da0"},
    ],
}
PRIVATE_WORLD = {
    "schema": 1, "id": "10000000-0000-4000-8000-000000000001", "name": "Old private meadow",
    "night": True, "character": {"description": "", "outfit": "", "hair": "", "style": "",
                                 "label": "", "hairColor": "#102030", "outfitColor": "#456789"},
    "entities": [], "terrain": [], "controls": ["jump", "sprint"],
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(doc):
    return json.dumps(doc, indent=2).encode()


def save_download(page, button, directory):
    try:
        with page.expect_download(timeout=60000) as downloaded:
            button.click()
    except Exception:
        print("Download error:", page.get_by_role("alert").all_text_contents(), flush=True)
        raise
    target = directory / downloaded.value.suggested_filename
    downloaded.value.save_as(target)
    return target.read_bytes()


def file_input(picker, name, data):
    picker.set_input_files({"name": name, "mimeType": "application/json", "buffer": data})


def gltf_json(data):
    magic, version, length, size, kind = struct.unpack_from("<4sIIII", data)
    assert (magic, version, length, kind) == (b"glTF", 2, len(data), 0x4E4F534A)
    return json.loads(data[20:20 + size])


def run(origin, evidence):
    origin_parts = urlparse(origin)
    assert origin_parts.hostname in ("localhost", "127.0.0.1", "::1")
    account_id = str(uuid.uuid4())
    mutations = []
    tower = (ROOT / "public" / TOWER).read_bytes()
    source_digest = digest(tower)
    assert source_digest == "0321c8f76c84d53a33f6fed20d128cd3460b3e24f87ff4bb36ee92f25cf3a3c6"
    with tempfile.TemporaryDirectory() as temp_dir, sync_playwright() as pw:
        directory = Path(temp_dir)
        browser = pw.chromium.launch(executable_path="/usr/bin/chromium", args=[
            "--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        context = browser.new_context(accept_downloads=True)
        signed_in = False

        def local_only(route):
            request = route.request
            url = urlparse(request.url)
            if url.scheme in ("blob", "data"):
                return route.continue_()
            if url.netloc != origin_parts.netloc:
                return route.abort()
            if request.method != "GET":
                mutations.append((request.method, url.path))
                return route.abort()
            if url.path.startswith("/api/"):
                fixture = {"/api/account/session": {"user": {"id": account_id, "displayName": "Local QA"} if signed_in else None},
                           "/api/worlds": {"worlds": []},
                           "/api/studio/library": {"accountId": account_id, "models": [], "nextCursor": None, "hasMore": False}}
                return route.fulfill(json=fixture.get(url.path, {}))
            return route.continue_()

        context.route("**/*", local_only)
        page = context.new_page()
        page.on("dialog", lambda dialog: dialog.accept() if dialog.type == "beforeunload" else dialog.dismiss())
        page.goto(origin + "/account/worlds", wait_until="domcontentloaded")
        page.get_by_role("button", name="Explore the empty editor").click()
        assert page.get_by_label("Import world JSON").is_disabled()
        signed_in = True
        page.reload(wait_until="domcontentloaded")
        page.get_by_role("button", name="Explore the empty editor").click()
        file_input(page.get_by_label("Import world JSON"), "old.world.json", json_bytes(PRIVATE_WORLD))
        page.get_by_text("Imported as a new private world.", exact=False).wait_for()
        saved_world = json.loads(save_download(page, page.get_by_role("button", name="Export JSON", exact=True), directory))
        new_id = saved_world.pop("id")
        assert new_id != PRIVATE_WORLD["id"] and uuid.UUID(new_id).version == 4
        assert saved_world == {k: v for k, v in PRIVATE_WORLD.items() if k != "id"}
        # Whole-world imports are edits and have their own eight-second autosave. The
        # portable picker is tested in a fresh untouched world. Block every API write.
        page.reload(wait_until="domcontentloaded")
        page.get_by_role("button", name="Explore the empty editor").click()
        assert all(method == "PUT" and path == "/api/worlds/" + new_id for method, path in mutations)
        earlier_world_autosaves = len(mutations)
        page.get_by_text("WorldBlueprint studio", exact=False).last.click()
        picker = page.get_by_label("Open WorldBlueprint JSON")
        source = json_bytes(BLUEPRINT)
        file_input(picker, "old-blueprint.json", source)
        page.get_by_text("Imported WorldBlueprint file, validated locally.").wait_for()
        download_blueprint = page.get_by_role("button", name="Download WorldBlueprint", exact=True)
        exported = save_download(page, download_blueprint, directory)
        assert json.loads(exported) == BLUEPRINT and exported == source
        file_input(picker, "wrong.json", json_bytes(PRIVATE_WORLD))
        page.get_by_text("Blueprint file is invalid", exact=True).wait_for()
        assert save_download(page, download_blueprint, directory) == source
        procedural = save_download(page, page.get_by_role("button", name="Export scene asset", exact=False), directory)
        gltf = gltf_json(procedural)
        assert gltf["meshes"] and gltf["materials"]
        # Seed the shape of an already saved, pre-source-field IndexedDB device record.
        # All subsequent model selection, preview and download use the regular gallery.
        await_seed = """async ({path,sha}) => {
          const blob = await (await fetch(path)).blob();
          await new Promise((resolve,reject) => {
            const req = indexedDB.open('worldifact-studio-models', 1);
            req.onupgradeneeded = () => {
              req.result.createObjectStore('metadata', {keyPath:'id'});
              req.result.createObjectStore('models');
            };
            req.onerror = () => reject(req.error);
            req.onsuccess = () => {
              const db = req.result;
              const tx = db.transaction(['metadata','models'],'readwrite');
              const id = crypto.randomUUID();
              tx.objectStore('metadata').add({id, prompt:'Historical terrace tower', byteLength:blob.size,
                sha256:sha, review:'UNREVIEWED', savedAt:'2025-01-01T00:00:00.000Z'});
              tx.objectStore('models').add(blob,id);
              tx.oncomplete = () => {db.close(); resolve()};
              tx.onabort = () => reject(tx.error);
            };
          });
        }"""
        page.evaluate(await_seed, {"path": "/" + TOWER.as_posix(), "sha": source_digest})
        page.goto(origin + "/account/models", wait_until="domcontentloaded")
        item = page.get_by_role("article").filter(has_text="Historical terrace tower")
        item.get_by_role("button", name="Preview 3D").click()
        download = page.get_by_role("button", name="Download original GLB")
        download.wait_for()
        gallery_bytes = save_download(page, download, directory)
        assert gallery_bytes == tower
        page.goto(origin + "/make", wait_until="domcontentloaded")
        page.get_by_label("Self-contained GLB").set_input_files({
            "name": "legacy-tower.glb", "mimeType": "model/gltf-binary", "buffer": gallery_bytes})
        page.get_by_text(source_digest, exact=False).wait_for()
        page.get_by_text("Geometry loaded · bounds", exact=False).wait_for(timeout=90000)
        tower_gltf = gltf_json(gallery_bytes)
        assert tower_gltf["images"] and all("bufferView" in image for image in tower_gltf["images"])
        assert len(mutations) == earlier_world_autosaves, mutations
        report = {"browser": "Chromium " + browser.version,
                  "scope": "Loopback app, fresh browser profile, synthetic read-only account API fixtures",
                  "private_world": {"route": "/account/worlds", "signed_out_import_disabled": True,
                                    "fields_preserved_except_new_world_id": True},
                  "portable_blueprint": {"route": "/account/worlds", "schema_version": 1,
                      "objects": len(BLUEPRINT["objects"]), "source_and_download_sha256": digest(source),
                      "invalid_replacement_preserved_previous_file": True,
                      "derived_procedural_glb_meshes": len(gltf["meshes"])},
                  "legacy_glb": {"routes": ["/account/models", "/make"], "source": "public/" + TOWER.as_posix(),
                      "original_and_download_sha256": source_digest, "bytes": len(tower),
                      "meshes": len(tower_gltf["meshes"]), "materials": len(tower_gltf["materials"]),
                      "embedded_images": len(tower_gltf["images"]), "rendered_after_download": True},
                  "private_world_autosave_requests_blocked": earlier_world_autosaves,
                  "portable_import_and_gallery_write_requests": 0, "api_writes_forwarded": 0}
        browser.close()
    if evidence:
        evidence.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:5181")
    parser.add_argument("--evidence", type=Path)
    opt = parser.parse_args()
    run(opt.origin, opt.evidence)
