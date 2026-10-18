/**
 * Record the actual Cube Chess startup demonstration on an NVIDIA Xorg display.
 * No game assets, moves, HUD elements, or animation timings are synthesized.
 *
 * Required: Node dependencies, Playwright Chromium, ffmpeg/ffprobe, xdpyinfo,
 * and a real NVIDIA-backed Xorg DISPLAY with a 1920x1080 screen (not Xvfb)
 * and a window manager that implements native fullscreen, such as Openbox.
 *
 * Configuration:
 *   DISPLAY=:0
 *   CUBE_RECORD_OUTPUT_DIR=/workspace/recordings/cube-original-gpu
 *   CUBE_RECORD_CAMERA=side        # side (gentle orbit) or native
 *   CUBE_RECORD_ENCODER=libx264    # libx264 or h264_nvenc
 *   CUBE_RECORD_MIN_FPS=27         # measured game-render cadence, not MP4 FPS
 *   CUBE_RECORD_PORT=4173
 *   CUBE_RECORD_PREFLIGHT_ONLY=1   # hardware/motion check without recording
 *   CUBE_RECORD_CHROMIUM=/path/to/chromium  # optional executable override
 */
import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdir, rename, stat, writeFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as delay } from "node:timers/promises";

const repoDir = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const width = 1920;
const height = 1080;
const seconds = 30;
const fps = 30;
const port = Number(process.env.CUBE_RECORD_PORT || 4173);
const minFps = Number(process.env.CUBE_RECORD_MIN_FPS || 27);
const cameraMode = process.env.CUBE_RECORD_CAMERA || "side";
const encoder = process.env.CUBE_RECORD_ENCODER || "libx264";
const preflightOnly = process.env.CUBE_RECORD_PREFLIGHT_ONLY === "1";
const outputDir = resolve(process.env.CUBE_RECORD_OUTPUT_DIR || join(repoDir, "recordings", "original-gpu"));
const name = "Cube_Chess_512_AI_Original_Demo_GPU_1080p";
const candidate = join(outputDir, `${name}.partial.mp4`);
const output = join(outputDir, `${name}.mp4`);
const metadataPath = join(outputDir, `${name}.json`);
const relative = "/Cube-Chess-512-AI-Open-Source-3D-Chess-Engine-Autonomous-AI-Game-Developer/guest.html";
const url = `http://127.0.0.1:${port}${relative}`;
const children = new Set();
let browser;
let server;
let aborted = null;
let hardTimer;
const metadata = {
  status: "started", startedAt: new Date().toISOString(),
  source: "Original repository guest.html and AttractModeController; legal engine moves",
  resolution: { width, height }, seconds, fps, cameraMode, encoder, minFps,
  output, preflightOnly, browserErrors: [],
};

function ensure(condition, message) {
  if (!condition) throw new Error(message);
}

function launch(command, args, options = {}) {
  const child = spawn(command, args, {
    cwd: repoDir, env: process.env, stdio: ["ignore", "pipe", "pipe"], ...options,
  });
  children.add(child);
  const job = { child, stdout: [], stderr: "", done: false, result: null };
  child.stdout?.on("data", (data) => job.stdout.push(data));
  child.stderr?.on("data", (data) => { job.stderr = (job.stderr + data).slice(-64_000); });
  job.closed = new Promise((resolveJob) => {
    const finish = (result) => {
      if (job.done) return;
      job.done = true;
      job.result = result;
      children.delete(child);
      resolveJob(result);
    };
    child.once("error", (error) => finish({ code: -1, error: error.message }));
    child.once("close", (code, signal) => finish({ code, signal }));
  });
  return job;
}

async function stopJob(job) {
  if (!job || job.done) return;
  job.child.kill("SIGTERM");
  await Promise.race([job.closed, delay(2000)]);
  if (!job.done) {
    job.child.kill("SIGKILL");
    await Promise.race([job.closed, delay(1000)]);
  }
}

async function finishJob(job, timeoutMs = 30_000) {
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; job.child.kill("SIGKILL"); }, timeoutMs);
  try {
    const result = await job.closed;
    ensure(!aborted, aborted);
    ensure(!timedOut, `Process exceeded ${timeoutMs} ms: ${job.child.spawnfile}`);
    ensure(result.code === 0, `${job.child.spawnfile} failed (${result.code ?? result.signal}): ${result.error || job.stderr.slice(-5000)}`);
    return { stdout: Buffer.concat(job.stdout), stderr: job.stderr };
  } finally { clearTimeout(timer); }
}

async function run(command, args, timeoutMs = 30_000) {
  return finishJob(launch(command, args), timeoutMs);
}

function abort(reason) {
  if (aborted) return;
  aborted = reason;
  for (const child of children) child.kill("SIGTERM");
  browser?.close().catch(() => {});
}

const onSignal = (signal) => abort(`Recording interrupted by ${signal}`);
process.on("SIGINT", onSignal);
process.on("SIGTERM", onSignal);

async function readTelemetry(page) {
  return page.evaluate(() => window.__cubeGpuRecording.snapshot());
}

async function installObservations(page) {
  await page.evaluate(({ cameraMode }) => {
    const app = window.__forgeMcpCubeApplication;
    const renderer = app.renderer;
    const camera = renderer.cameraController;
    const scene = renderer.sceneController;
    const originalRender = scene.render;
    const originalCameraUpdate = camera.update;
    const originalMove = renderer.executeAutomatedMove;
    const cameraAxis = camera.camera.position.clone().set(0, 1, 0);
    let previousYaw = 0;
    let previousZoom = 1;
    let cameraStartedAt = performance.now();
    let observations;
    let previousPositions;

    function reset(phase) {
      previousPositions = new Map();
      observations = {
        phase, startedAt: performance.now(), frameTimes: [], levelsSeen: [], introFirstFrames: [],
        moves: [], animationFrames: 0, animatedMeshChanges: 0,
        minCameraY: Infinity, minElevationDegrees: Infinity,
        maxElevationDegrees: -Infinity, minAzimuth: Infinity, maxAzimuth: -Infinity,
        maxRenderCalls: 0, maxTriangles: 0, hiddenFrames: 0,
      };
    }

    // Keep the camera above the highest board plane. The native target still
    // follows the destination of each original automated move.
    camera.controls.maxPolarAngle = Math.PI / 2 - 0.34;
    camera.update = function (...args) {
      originalCameraUpdate.apply(this, args);
      if (cameraMode === "side") {
        const elapsed = Math.max(0, (performance.now() - cameraStartedAt) / 1000);
        const introBlend = Math.min(1, Math.max(0, (elapsed - 2.3) / 3));
        const blend = introBlend * introBlend * (3 - 2 * introBlend);
        const yaw = blend * (0.46 * Math.sin(elapsed * 0.16) + 0.13 * Math.sin(elapsed * 0.37));
        const zoom = 1 - blend * 0.055 * (0.5 + 0.5 * Math.sin(elapsed * 0.22));
        const deltaYaw = yaw - previousYaw;
        const zoomRatio = zoom / previousZoom;
        const rotateOffset = (position, target) => {
          position.sub(target).applyAxisAngle(cameraAxis, deltaYaw).multiplyScalar(zoomRatio).add(target);
        };
        rotateOffset(this.camera.position, this.controls.target);
        if (this.desiredPosition && this.desiredTarget) rotateOffset(this.desiredPosition, this.desiredTarget);
        previousYaw = yaw;
        previousZoom = zoom;
      }
      this.camera.position.y = Math.max(9.55, this.camera.position.y);
      if (this.desiredPosition) this.desiredPosition.y = Math.max(9.55, this.desiredPosition.y);
      this.controls.update();
    };

    renderer.executeAutomatedMove = function (move, ...args) {
      const equals = (candidate) => candidate.pieceId === move?.pieceId &&
        ["x", "y", "z"].every((axis) => candidate.from[axis] === move.from[axis] && candidate.to[axis] === move.to[axis]);
      const legal = app.presentation.getLegalMovesForSide().some(equals);
      if (!legal) throw new Error("Recorder observed an invalid automated move");
      const executed = originalMove.call(this, move, ...args);
      if (executed) observations.moves.push({
        atSeconds: (performance.now() - observations.startedAt) / 1000,
        sequence: app.presentation.moveSequence, pieceId: move.pieceId,
        from: { ...move.from }, to: { ...move.to }, kind: move.kind,
        verifiedAgainstLegalMoves: true,
      });
      return executed;
    };

    scene.render = function (...args) {
      const result = originalRender.apply(this, args);
      const now = performance.now();
      observations.frameTimes.push(now);
      if (document.hidden) observations.hiddenFrames += 1;
      const level = renderer.demoIntroLevel;
      if (level != null && renderer.boardRenderer.activeLevel === level && !observations.levelsSeen.includes(level)) {
        observations.levelsSeen.push(level);
        observations.introFirstFrames.push({
          level, boardLevel: renderer.boardRenderer.activeLevel,
          atSeconds: (now - observations.startedAt) / 1000,
        });
      }
      if (renderer.pieceRenderer.animations.size) observations.animationFrames += 1;
      let meshMoved = false;
      for (const [id, object] of renderer.pieceRenderer.pieces) {
        const p = object.position;
        const previous = previousPositions.get(id);
        if (previous && Math.abs(p.x - previous[0]) + Math.abs(p.y - previous[1]) + Math.abs(p.z - previous[2]) > 0.00001) meshMoved = true;
        previousPositions.set(id, [p.x, p.y, p.z]);
      }
      if (meshMoved) observations.animatedMeshChanges += 1;
      const offset = camera.camera.position.clone().sub(camera.controls.target);
      const elevation = Math.atan2(offset.y, Math.hypot(offset.x, offset.z)) * 180 / Math.PI;
      const azimuth = Math.atan2(offset.x, offset.z);
      observations.minCameraY = Math.min(observations.minCameraY, camera.camera.position.y);
      observations.minElevationDegrees = Math.min(observations.minElevationDegrees, elevation);
      observations.maxElevationDegrees = Math.max(observations.maxElevationDegrees, elevation);
      observations.minAzimuth = Math.min(observations.minAzimuth, azimuth);
      observations.maxAzimuth = Math.max(observations.maxAzimuth, azimuth);
      observations.maxRenderCalls = Math.max(observations.maxRenderCalls, scene.renderer.info.render.calls);
      observations.maxTriangles = Math.max(observations.maxTriangles, scene.renderer.info.render.triangles);
      return result;
    };

    window.__cubeGpuRecording = {
      reset,
      restart(phase) {
        return new Promise((resolveRestart, rejectRestart) => {
          requestAnimationFrame(() => {
            try {
              reset(phase);
              app.attractMode.start();
              // Use the same action as the menu's Close button, so its large
              // modal does not cover the demo. Keep the original game HUD.
              app.renderer.closeMenu();
              camera.fitBoard(true);
              previousYaw = 0;
              previousZoom = 1;
              cameraStartedAt = performance.now();
              // Submit the actual initial scene in this paint opportunity.
              // Otherwise the native 280ms timer can advance to level1 before
              // the first render after a restart. Observe the draw normally;
              // never seed an unrendered level into the intro evidence.
              camera.update();
              scene.render(camera.camera);
              resolveRestart();
            } catch (error) { rejectRestart(error); }
          });
        });
      },
      snapshot() {
        const { frameTimes, ...result } = observations;
        const elapsed = (performance.now() - observations.startedAt) / 1000;
        const intervals = frameTimes.slice(1).map((time, index) => time - frameTimes[index]).sort((a, b) => a - b);
        const rect = scene.renderer.domElement.getBoundingClientRect();
        return {
          ...result, elapsedSeconds: elapsed, renderedFrames: frameTimes.length,
          renderedFps: frameTimes.length / Math.max(elapsed, 0.001),
          frameIntervalP95Ms: intervals[Math.floor(intervals.length * 0.95)] ?? null,
          hidden: document.hidden, appState: app.presentation.appState,
          moveSequence: app.presentation.moveSequence, busy: app.presentation.busy,
          canvas: { x: rect.x, y: rect.y, width: rect.width, height: rect.height },
          hudVisible: app.hud.element.getBoundingClientRect().height > 0,
          activePieces: renderer.pieceRenderer.pieces.size,
          contextLost: scene.renderer.getContext().isContextLost(),
        };
      },
    };
    reset("warmup");
  }, { cameraMode });
}

function checkTelemetry(telemetry, phase) {
  ensure(!telemetry.hidden && telemetry.hiddenFrames === 0, `${phase}: browser lost foreground visibility`);
  ensure(telemetry.appState === "demo" && telemetry.hudVisible, `${phase}: original demo or HUD missing`);
  ensure(!telemetry.contextLost, `${phase}: WebGL context lost`);
  ensure(telemetry.renderedFps >= minFps, `${phase}: game rendered ${telemetry.renderedFps.toFixed(1)} FPS, below ${minFps}`);
  ensure(telemetry.moves.length >= (phase === "capture" ? 12 : 3), `${phase}: original legal moves did not advance (${telemetry.moves.length})`);
  ensure(telemetry.animationFrames >= (phase === "capture" ? 100 : 25), `${phase}: piece animations did not advance`);
  ensure(telemetry.animatedMeshChanges >= (phase === "capture" ? 100 : 25), `${phase}: rendered piece positions were frozen`);
  ensure(telemetry.levelsSeen.join(",") === "0,1,2,3,4,5,6,7", `${phase}: eight-level intro incomplete: ${telemetry.levelsSeen.join(",")}`);
  ensure(telemetry.minCameraY >= 9.54 && telemetry.minElevationDegrees > 0, `${phase}: camera went below a board plane`);
}

async function verifyPixels(path) {
  const result = await run("ffmpeg", [
    "-hide_banner", "-loglevel", "error", "-i", path,
    "-vf", "crop=iw*0.70:ih*0.76:iw*0.15:ih*0.12,scale=160:90,fps=2,format=gray",
    "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1",
  ], 25_000);
  const frameSize = 160 * 90;
  const count = result.stdout.length / frameSize;
  ensure(Number.isInteger(count) && count >= 58, "Decoded video has too few QA frames");
  const samples = [];
  const hashes = new Set();
  let previous;
  for (let index = 0; index < count; index++) {
    const pixels = result.stdout.subarray(index * frameSize, (index + 1) * frameSize);
    let sum = 0; let squared = 0; let bright = 0; let difference = 0;
    for (let p = 0; p < pixels.length; p++) {
      const value = pixels[p];
      sum += value; squared += value * value;
      if (value > 45) bright++;
      if (previous) difference += Math.abs(value - previous[p]);
    }
    const mean = sum / frameSize;
    const sample = {
      seconds: index / 2, mean,
      standardDeviation: Math.sqrt(Math.max(0, squared / frameSize - mean * mean)),
      brightFraction: bright / frameSize,
      differenceFromPrevious: previous ? difference / frameSize : null,
    };
    samples.push(sample);
    hashes.add(createHash("sha256").update(pixels).digest("hex"));
    previous = pixels;
  }
  const blank = samples.filter((s) => s.standardDeviation < 5 || s.brightFraction < 0.005);
  const moving = samples.slice(1).filter((s) => s.differenceFromPrevious > 0.20).length;
  ensure(blank.length === 0, `Video QA found ${blank.length} blank/dark board-region frames`);
  ensure(hashes.size >= 15 && moving / (count - 1) > 0.25, "Video QA detected frozen screen capture");
  return { sampledFrames: count, uniqueFrames: hashes.size, movingPairs: moving, blankFrames: blank.length, samples };
}

async function main() {
  await mkdir(outputDir, { recursive: true });
  ensure(process.env.DISPLAY, "DISPLAY is required: launch NVIDIA Xorg at 1920x1080; Xvfb/software rendering is not accepted");
  ensure(Number.isInteger(port) && port > 1024 && port < 65536, "Invalid CUBE_RECORD_PORT");
  ensure(Number.isFinite(minFps) && minFps >= 20 && minFps <= 60, "CUBE_RECORD_MIN_FPS must be between 20 and 60");
  ensure(["side", "native"].includes(cameraMode), "CUBE_RECORD_CAMERA must be side or native");
  ensure(["libx264", "h264_nvenc"].includes(encoder), "CUBE_RECORD_ENCODER must be libx264 or h264_nvenc");
  hardTimer = setTimeout(() => abort("Three-minute recorder deadline exceeded"), 180_000);

  const display = await run("xdpyinfo", ["-display", process.env.DISPLAY], 10_000);
  const dimensions = display.stdout.toString().match(/dimensions:\s+(\d+)x(\d+) pixels/);
  ensure(dimensions && Number(dimensions[1]) === width && Number(dimensions[2]) === height,
    `Xorg screen must be exactly ${width}x${height}; set its virtual screen before launching the recorder`);
  metadata.display = { name: process.env.DISPLAY, width: Number(dimensions[1]), height: Number(dimensions[2]) };
  metadata.sourceCommit = (await run("git", ["rev-parse", "HEAD"], 5000)).stdout.toString().trim();
  await run("ffprobe", ["-version"], 5000);
  const encodeArgs = encoder === "h264_nvenc"
    ? ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "18", "-b:v", "0", "-bf", "0"]
    : ["-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency", "-crf", "18"];
  await run("ffmpeg", ["-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=128x128:r=30", "-frames:v", "1", ...encodeArgs, "-f", "null", "-"], 12_000);

  server = launch(process.execPath, ["node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", String(port), "--strictPort"]);
  let available = false;
  for (let attempt = 0; attempt < 120; attempt++) {
    ensure(!server.done, `Vite exited before readiness: ${server.stderr}`);
    ensure(!aborted, aborted);
    try { if ((await fetch(url, { signal: AbortSignal.timeout(1000) })).ok) { available = true; break; } } catch {}
    await delay(250);
  }
  ensure(available, "Original Cube Chess Vite page did not become available");

  const browserEnv = { ...process.env };
  // Remove inherited software-renderer selectors; the unmasked WebGL assertion
  // below remains authoritative and fails instead of accepting CPU fallback.
  for (const key of ["LIBGL_ALWAYS_SOFTWARE", "GALLIUM_DRIVER", "MESA_LOADER_DRIVER_OVERRIDE", "MESA_GL_VERSION_OVERRIDE", "MESA_GLSL_VERSION_OVERRIDE", "VK_ICD_FILENAMES", "VK_DRIVER_FILES"]) delete browserEnv[key];
  browser = await chromium.launch({
    headless: false, env: browserEnv,
    executablePath: process.env.CUBE_RECORD_CHROMIUM || undefined,
    ignoreDefaultArgs: ["--enable-unsafe-swiftshader"],
    args: [
      "--ozone-platform=x11", "--enable-gpu", "--enable-webgl",
      "--use-gl=angle", "--use-angle=gl", "--ignore-gpu-blocklist",
      "--disable-software-rasterizer", "--disable-gpu-sandbox",
      "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
      "--disable-backgrounding-occluded-windows", "--disable-dev-shm-usage",
      "--force-device-scale-factor=1", "--autoplay-policy=no-user-gesture-required",
      "--kiosk", "--window-position=0,0", `--window-size=${width},${height}`,
    ],
  });
  const context = await browser.newContext({
    // A headed emulated viewport adds Chromium frame compensation (+8/+85)
    // to the native window. Record the real fullscreen surface instead.
    viewport: null, locale: "en-US",
    reducedMotion: "no-preference",
  });
  const page = await context.newPage();
  page.on("pageerror", (error) => metadata.browserErrors.push(error.message));
  page.setDefaultTimeout(30_000);
  await page.bringToFront();
  // Playwright creates this page after Chromium starts, so --kiosk alone does
  // not fullscreen its window. The Xorg window manager must apply the state.
  const windowSession = await context.newCDPSession(page);
  const { windowId } = await windowSession.send("Browser.getWindowForTarget");
  await windowSession.send("Browser.setWindowBounds", {
    windowId, bounds: { windowState: "fullscreen" },
  });
  try {
    await page.waitForFunction(({ width, height }) =>
      innerWidth === width && innerHeight === height &&
      outerWidth === width && outerHeight === height &&
      screenX === 0 && screenY === 0 && devicePixelRatio === 1,
    { width, height }, { timeout: 10_000 });
  } finally {
    metadata.browserWindow = await windowSession.send("Browser.getWindowForTarget");
    metadata.nativeViewport = await page.evaluate(() => ({
      width: innerWidth, height: innerHeight, outerWidth, outerHeight,
      screenX, screenY, devicePixelRatio,
    }));
    await windowSession.detach();
  }
  await page.goto(url, { waitUntil: "domcontentloaded", timeout: 45_000 });
  await page.locator("canvas.game-canvas").waitFor({ state: "visible" });
  await page.waitForFunction(() => window.__forgeMcpCubeApplication?.presentation?.appState === "demo");
  await page.bringToFront();
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(() => window.__forgeMcpCubeApplication.attractMode.stop());
  await page.waitForFunction(() => !window.__forgeMcpCubeApplication.presentation.busy);
  await page.evaluate(() => {
    const app = window.__forgeMcpCubeApplication;
    app.renderer.startDemo();
    app.renderer.closeMenu();
    app.renderer.cameraController.fitBoard(true);
  });
  await page.waitForFunction(() => {
    const pieces = [...window.__forgeMcpCubeApplication.renderer.pieceRenderer.pieces.values()];
    return pieces.length === 32 && pieces.every((piece) => piece.userData.highDetailModelState === "ready");
  }, null, { timeout: 45_000 });
  metadata.visualModels = await page.evaluate(() => {
    const app = window.__forgeMcpCubeApplication;
    const pieces = [...app.renderer.pieceRenderer.pieces.values()];
    return {
      preset: app.presentation.gameConfig.pieceSet,
      activePieces: pieces.length,
      readyHighDetailPieces: pieces.filter((piece) => piece.userData.highDetailModelState === "ready").length,
      sources: [...new Set(pieces.map((piece) => piece.userData.forgeVisualSource))],
    };
  });
  metadata.webgl = await page.evaluate(() => {
    const gl = window.__forgeMcpCubeApplication.renderer.sceneController.renderer.getContext();
    const extension = gl.getExtension("WEBGL_debug_renderer_info");
    return {
      vendor: extension ? gl.getParameter(extension.UNMASKED_VENDOR_WEBGL) : "",
      renderer: extension ? gl.getParameter(extension.UNMASKED_RENDERER_WEBGL) : "",
      version: gl.getParameter(gl.VERSION), contextLost: gl.isContextLost(),
      viewport: { width: innerWidth, height: innerHeight, outerWidth, outerHeight, screenX, screenY },
    };
  });
  const rendererIdentity = `${metadata.webgl.vendor} ${metadata.webgl.renderer}`;
  ensure(/NVIDIA/i.test(rendererIdentity) && !/swiftshader|llvmpipe|softpipe|lavapipe|software/i.test(rendererIdentity),
    `Hardware NVIDIA WebGL required; actual renderer: ${rendererIdentity}`);
  ensure(!metadata.webgl.contextLost, "NVIDIA WebGL context was lost");
  ensure(metadata.webgl.viewport.width === width && metadata.webgl.viewport.height === height &&
    metadata.webgl.viewport.outerWidth === width && metadata.webgl.viewport.outerHeight === height &&
    metadata.webgl.viewport.screenX === 0 && metadata.webgl.viewport.screenY === 0,
    `Chromium kiosk does not cover the Xorg screen: ${JSON.stringify(metadata.webgl.viewport)}`);
  console.log(`NVIDIA WebGL verified: ${metadata.webgl.renderer}`);

  await installObservations(page);
  // Allow the actual scene to compile its shaders before testing cadence.
  await page.waitForTimeout(1500);
  await page.evaluate(() => window.__forgeMcpCubeApplication.attractMode.stop());
  await page.waitForFunction(() => !window.__forgeMcpCubeApplication.presentation.busy);
  await page.evaluate(() => window.__cubeGpuRecording.restart("preflight"));
  await page.waitForTimeout(8500);
  metadata.preflight = await readTelemetry(page);
  await page.screenshot({ path: join(outputDir, "preflight.png") });
  checkTelemetry(metadata.preflight, "preflight");
  console.log(`Preflight passed: ${metadata.preflight.renderedFps.toFixed(1)} rendered FPS, ${metadata.preflight.moves.length} legal moves, all eight intro levels.`);
  if (preflightOnly) { metadata.status = "preflight_passed"; return; }

  await page.evaluate(() => window.__forgeMcpCubeApplication.attractMode.stop());
  await page.waitForFunction(() => !window.__forgeMcpCubeApplication.presentation.busy);
  await page.evaluate(() => {
    const app = window.__forgeMcpCubeApplication;
    app.renderer.startDemo();
    app.renderer.closeMenu();
    app.renderer.cameraController.fitBoard(true);
    window.__cubeGpuRecording.reset("capture-pending");
  });
  await page.waitForTimeout(100);

  const capture = launch("ffmpeg", [
    "-y", "-hide_banner", "-loglevel", "warning", "-nostdin",
    "-progress", "pipe:1", "-stats_period", "0.1",
    "-thread_queue_size", "512", "-f", "x11grab", "-draw_mouse", "0",
    "-framerate", String(fps), "-video_size", `${width}x${height}`,
    "-i", `${process.env.DISPLAY}+0,0`,
    "-an", "-frames:v", String(seconds * fps), "-r", String(fps),
    ...encodeArgs, "-pix_fmt", "yuv420p", "-movflags", "+faststart", candidate,
  ]);
  let firstFrame = false;
  let progressBuffer = "";
  capture.child.stdout.on("data", (chunk) => {
    progressBuffer += chunk.toString();
    const lines = progressBuffer.split("\n");
    progressBuffer = lines.pop();
    for (const line of lines) if (/^frame=\s*[1-9]\d*\s*$/.test(line)) firstFrame = true;
  });
  for (let attempt = 0; attempt < 400 && !firstFrame; attempt++) {
    ensure(!capture.done, `FFmpeg stopped before its first captured frame: ${capture.stderr}`);
    await delay(25);
  }
  ensure(firstFrame, "FFmpeg did not capture a first frame within 10 seconds");
  // Start the untouched eight-layer reveal only after recording is underway.
  await page.evaluate(() => window.__cubeGpuRecording.restart("capture"));
  console.log("Recording original startup demo: 30 seconds, 1920x1080, 30 FPS.");
  await finishJob(capture, 45_000);
  metadata.capture = await readTelemetry(page);
  metadata.ffmpegLog = capture.stderr;
  checkTelemetry(metadata.capture, "capture");
  ensure(metadata.capture.elapsedSeconds >= 28.5 && metadata.capture.elapsedSeconds <= 33.5,
    `Real-time capture cadence drifted: ${metadata.capture.elapsedSeconds.toFixed(2)} wall-clock seconds for a 30-second movie`);
  await page.evaluate(() => window.__forgeMcpCubeApplication.attractMode.stop());

  const probe = await run("ffprobe", ["-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=width,height,avg_frame_rate,nb_read_frames,codec_name,pix_fmt:format=duration,size", "-of", "json", candidate], 20_000);
  metadata.video = JSON.parse(probe.stdout.toString());
  const stream = metadata.video.streams?.[0];
  ensure(stream?.width === width && stream?.height === height && stream?.avg_frame_rate === "30/1", "MP4 is not 1920x1080 at 30 FPS");
  ensure(Number(stream.nb_read_frames) === 900, `Expected 900 video frames, got ${stream?.nb_read_frames}`);
  ensure(Math.abs(Number(metadata.video.format.duration) - seconds) < 0.1, "MP4 duration is not 30 seconds");
  ensure((await stat(candidate)).size > 500_000, "MP4 is unexpectedly small");
  metadata.pixelQA = await verifyPixels(candidate);
  const thumbnailFrames = [3, 42, 144, 300, 600, 885];
  const selection = thumbnailFrames.map((frame) => `eq(n\\,${frame})`).join("+");
  await run("ffmpeg", ["-y", "-hide_banner", "-loglevel", "error", "-i", candidate, "-vf", `select=${selection},scale=640:360`, "-vsync", "vfr", "-q:v", "3", join(outputDir, "thumb-%02d.jpg")], 25_000);
  await run("ffmpeg", ["-y", "-hide_banner", "-loglevel", "error", "-framerate", "1", "-start_number", "1", "-i", join(outputDir, "thumb-%02d.jpg"), "-vf", "tile=3x2", "-frames:v", "1", "-q:v", "3", join(outputDir, "contact-sheet.jpg")], 10_000);
  metadata.thumbnails = thumbnailFrames.map((frame, index) => ({ time: frame / fps, path: join(outputDir, `thumb-${String(index + 1).padStart(2, "0")}.jpg`) }));
  await rename(candidate, output);
  metadata.status = "passed";
  console.log(`Recording and motion QA passed: ${output}`);
}

try {
  await main();
} catch (error) {
  metadata.status = "failed";
  metadata.error = error.stack || String(error);
  console.error(metadata.error);
  process.exitCode = 1;
} finally {
  clearTimeout(hardTimer);
  if (browser) await browser.close().catch(() => {});
  await stopJob(server);
  for (const child of [...children]) {
    child.kill("SIGTERM");
    const timer = setTimeout(() => child.kill("SIGKILL"), 1500);
    timer.unref();
  }
  metadata.finishedAt = new Date().toISOString();
  await mkdir(outputDir, { recursive: true }).catch(() => {});
  await writeFile(metadataPath, JSON.stringify(metadata, null, 2) + "\n").catch((error) => {
    console.error(`Could not save recording metadata: ${error.message}`);
    process.exitCode = 1;
  });
  process.off("SIGINT", onSignal);
  process.off("SIGTERM", onSignal);
}
