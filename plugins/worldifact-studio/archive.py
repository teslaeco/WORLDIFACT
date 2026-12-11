"""Build or check the exact ZIP selected in the plugin upload dialog."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
UPLOAD = "WORLDIFACT-Studio-DO-PANELU.zip"
FILES = (
    "plugin.json",
    ".codex-plugin/plugin.json",
    "mcp.json",
    "assets/studio.png",
    "assets/runicon.png",
)
STUDIO = "https://studio-pilot.worldifact.com"
ICON_HASHES = {
    "assets/studio.png": "353973afedda98853d66d4d899e711e47035f829569309f38bc4add095cd8779",
    "assets/runicon.png": "4bd46e50ad3e448f0386021bd9201518fd77f9f9a3ba88a911bce6f0afe9481c",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(path):
    with ZipFile(path) as archive:
        names = archive.namelist()
        if ".codex-plugin/plugin.json" not in names and any(
            Path(n).name.startswith("WORLDIFACT-Studio-") and n.endswith(".zip") for n in names
        ):
            raise ValueError(f"Owner package selected. Choose {UPLOAD} (the standalone plugin ZIP).")
        require(sorted(names) == sorted(FILES), f"Expected exactly these five entries: {', '.join(FILES)}")
        require(all(0 < member.file_size <= 1024 * 1024 for member in archive.infolist()),
                "Unexpected size for a Studio package entry")
        # Reading the entries also verifies their CRCs, including the hidden manifest.
        root, overlay, mcp = [json.loads(archive.read(name).decode("utf-8")) for name in FILES[:3]]
        ext = root["extensions"]["com.openai"]
        ui = ext["interface"]
        require(root["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json" and
                mcp["$schema"] == "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
                "Expected the Agent Plugins 1.0.0 schemas")
        require(root["name"] == "worldifact-studio" and ui["displayName"] == "WORLDIFACT Studio" and
                root["author"]["email"] == "support@worldifact.com", "Incorrect Studio identity or contact")
        require(all(root[key] == overlay[key] for key in ("name", "version", "description")) and
                ui == overlay["interface"] and overlay["extensions"]["com.openai"] ==
                {key: ext[key] for key in ("review", "publication")}, "Plugin manifests disagree")
        require(all(data.get("apps") is None for data in
                    (root, overlay, ext, overlay["extensions"]["com.openai"])), "Unexpected apps declaration")
        require(ui.get("websiteURL") == STUDIO + "/", "Incorrect Studio website URL")
        require(ui["logo"] == ui["composerIcon"] == "./assets/studio.png", "Invalid cover path")
        servers = mcp["mcpServers"]
        require(set(servers) == {"worldifact-studio"}, "Expected one Studio MCP server")
        server = servers["worldifact-studio"]
        require(server["type"] == "streamable-http" and server["url"] == STUDIO + "/mcp",
                "Incorrect MCP transport or endpoint")
        require(server["extensions"]["com.openai"]["auth"] == {
            "type": "oauth", "client": {"mode": "cimd"}, "baseScopes": ["studio:samples"],
            "resource": STUDIO + "/mcp", "authorizationUrl": STUDIO + "/oauth/authorize",
            "tokenUrl": STUDIO + "/oauth/token",
        }, "Incorrect Studio OAuth configuration")
        for name, digest in ICON_HASHES.items():
            require(hashlib.sha256(archive.read(name)).hexdigest() == digest, f"Unexpected icon: {name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(path):
    # Reuse the reviewed draft's timestamp and compression to reproduce its bytes.
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        candidate = Path(tmp) / UPLOAD
        with ZipFile(candidate, "w") as archive:
            for name in FILES:
                info = ZipInfo(name, (2026, 12, 9, 1, 8, 50))
                info.create_system = 3
                archive.writestr(info, (HERE / "package" / name).read_bytes(), ZIP_DEFLATED, 6)
        digest = validate(candidate)
        candidate.replace(path)
    return digest


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["build", "check"])
    cli.add_argument("zip", type=Path, nargs="?", default=HERE / UPLOAD)
    args = cli.parse_args()
    try:
        digest = (build if args.command == "build" else validate)(args.zip)
    except (OSError, ValueError, BadZipFile, KeyError, TypeError, RuntimeError) as error:
        cli.exit(1, f"Invalid Studio ZIP: {error}\n")
    print(f"{digest}  {args.zip.name}")
