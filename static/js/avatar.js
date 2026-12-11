import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

// ================== SETTINGS ==================
const box = document.getElementById("avatar");
const MODEL_FILE = box.dataset.model; // set in index.html with url_for(...)
const CHAT_URL = box.dataset.chatUrl; // Flask /chat route
const HISTORY_URL = box.dataset.historyUrl; // Flask /history route
const RESET_URL = box.dataset.resetUrl; // Flask /reset route
const MODELS_URL = box.dataset.modelsUrl;
const UPLOAD_URL = box.dataset.uploadUrl;
const CHARACTERS_URL = box.dataset.charactersUrl;
const IMPORT_URL = box.dataset.importUrl;
const isMobileDevice = window.matchMedia(
    "(max-width: 800px), (pointer: coarse)",
).matches;

if (isMobileDevice) {
    document.body.classList.add("mobile-lite");
}

// Text-to-speech voice. Leave empty to auto-pick a voice for the selected language.
// To force one, run avatar.listVoices() in the browser console and paste a name here.
const ENABLE_VOICE = false;
const VOICE_NAME = "";

const EMOTIONS = ["neutral", "happy", "sad", "angry", "surprised", "relaxed"];

// Your custom looks. Any emotion NOT listed here uses the normal one (value 1).
// Add more lines to make your own, e.g.  worried: { sad: 0.4, surprised: 0.3 }
const PRESETS = {
    happy: { happy: 0.58, relaxed: 0.18 },
    sad: { sad: 0.48, ih: 0.12 },
    angry: { angry: 0.5, sad: 0.1 },
    surprised: { surprised: 0.55 },
    relaxed: { relaxed: 0.32 },
};

// Every expression that an emotion is allowed to touch (all get cleared first)
const FACE_KEYS = [...EMOTIONS, "aa", "ih", "ou", "ee", "oh"];
const target = {};

// ================== SCENE SETUP ==================
const clock = new THREE.Clock();

const renderer = isMobileDevice
    ? null
    : new THREE.WebGLRenderer({ antialias: true, alpha: true });
if (renderer) {
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1));
    box.appendChild(renderer.domElement);
}

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 20);
camera.zoom = 1.3;
camera.position.set(0, 1.35, 0.7); // close-up character framing
camera.lookAt(0, 1.3, 0);

const gazeTarget = new THREE.Object3D();
const desiredGazePosition = new THREE.Vector3();
const gazeRayPoint = new THREE.Vector3();
const gazeDirection = new THREE.Vector3();
const pointerHeadTarget = { x: 0, y: 0, z: 0 };
const pointerHeadOffset = { x: 0, y: 0, z: 0 };
scene.add(gazeTarget);

const light = new THREE.DirectionalLight(0xffffff, Math.PI);
light.position.set(1, 1, 1);
scene.add(light);
scene.add(new THREE.AmbientLight(0xff0000, 0.6));

const EXTRA = 3; // canvas is larger than the visible frame to preserve close-up framing

function resize() {
    if (!renderer) return;
    const w = box.clientWidth * EXTRA;
    const h = box.clientHeight * EXTRA;
    renderer.setSize(w, h);
    camera.aspect = w / h;

    // widen the field of view so she stays the same size inside the div
    const baseFov = 30;
    camera.fov = THREE.MathUtils.radToDeg(
        2 * Math.atan(EXTRA * Math.tan(THREE.MathUtils.degToRad(baseFov / 2))),
    );
    camera.updateProjectionMatrix();
}
new ResizeObserver(resizeAvatar).observe(box);
window.addEventListener("resize", resizeAvatar);
resize();

// ================== SHARED ANIMATION STATE ==================
// Declare these before model loading; the first load may reset animations
// immediately, before the rest of the page script is reached.
let vrm = null;
let modelLoadId = 0;
let activeModelFilename = "character.vrm";
let talking = false;
let mouthTimer = 0;
let visualTalkTimer = null;
let emotionTimer = null;
let activeAnim = null;
let useNativeArmPose = false;
let blinkTimer = null;
let gazeFocus = { x: 0, y: 0 };
let gazeShift = { x: 0, y: 0 };
let gazeShiftTarget = { x: 0, y: 0 };
let gazeShiftEndAt = 0;
let nextGazeShiftAt = 5 + Math.random() * 4;
let idleLean = 0;
let idleLeanTarget = 0;
let idleLeanEndAt = 0;
let nextIdleLeanAt = 7 + Math.random() * 6;
let nextIdleFaceAt = 12 + Math.random() * 8;
let idleFaceEndAt = 0;
let idleFaceActive = false;
let pointerSamples = [];
let pointerFatigueTriggered = false;
let pointerFatigueResetTimer = null;
let pointerFatigueWarningCount = 0;

const loader = new GLTFLoader();
loader.register((parser) => new VRMLoaderPlugin(parser));

function loadVrmModel(modelUrl, modelFilename = "") {
    if (isMobileDevice) return;
    const loadId = ++modelLoadId;
    stopAvatarAnimations();

    loader.load(
        modelUrl,
        (gltf) => {
            if (loadId !== modelLoadId) {
                VRMUtils.deepDispose(gltf.scene);
                return;
            }
            if (vrm) {
                scene.remove(vrm.scene);
                VRMUtils.deepDispose(vrm.scene);
            }

            vrm = gltf.userData.vrm;
            activeModelFilename = modelFilename;
            VRMUtils.rotateVRM0(vrm);
            const isLegacyVrm = Boolean(gltf.parser.json.extensions?.VRM);
            useNativeArmPose = isLegacyVrm;
            vrm.scene.traverse((object) => (object.frustumCulled = false));
            scene.add(vrm.scene);
            vrm.scene.rotation.y += THREE.MathUtils.degToRad(-10);
            if (vrm.lookAt) vrm.lookAt.target = gazeTarget;

            box.style.opacity = 1;
            box.style.right = "0";
            box.style.top = "0";
            resetFace();
            stopAvatarAnimations();
            applyRestPose();
            positionModelCamera();
            gazeFocus.x = 0;
            gazeFocus.y = 0;
            gazeShift.x = 0;
            gazeShift.y = 0;
            gazeShiftTarget.x = 0;
            gazeShiftTarget.y = 0;
            gazeShiftEndAt = 0;
            nextGazeShiftAt = clock.elapsedTime + 5 + Math.random() * 4;
            idleLean = 0;
            idleLeanTarget = 0;
            idleLeanEndAt = 0;
            nextIdleLeanAt = clock.elapsedTime + 7 + Math.random() * 6;
            idleFaceEndAt = 0;
            idleFaceActive = false;
            nextIdleFaceAt = clock.elapsedTime + 12 + Math.random() * 8;
            nextBlink = clock.elapsedTime + 3.2 + Math.random() * 3;
            setGazeTarget(0, 0);
            gazeTarget.position.copy(desiredGazePosition);
            showEmotion("neutral");
        },
        undefined,
        (err) => {
            console.error("Could not load VRM model from " + modelUrl, err);
            addMessage("ai", "I couldn't load that VRM model.", "error");
        },
    );
}

if (!isMobileDevice) {
    loadVrmModel(MODEL_FILE, "character.vrm");
}

function resizeAvatar() {
    resize();
    if (vrm) positionModelCamera();
}

function positionModelCamera() {
    camera.position.set(0, 1.35, 0.7);
    camera.lookAt(0, 1.3, 0);

    if (!vrm) return;

    vrm.scene.updateWorldMatrix(true, true);
    const bounds = new THREE.Box3().setFromObject(vrm.scene);
    if (bounds.isEmpty()) return;

    const size = bounds.getSize(new THREE.Vector3());
    const center = bounds.getCenter(new THREE.Vector3());
    const targetY = bounds.min.y + size.y * 0.89;
    const cameraPadding = 1.03;
    const framingHeight = size.y * 0.32;
    const halfFov = Math.atan(
        Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) / EXTRA,
    );
    const distance =
        (framingHeight / (2 * Math.tan(halfFov))) * cameraPadding;
    const targetX = center.x;

    camera.position.set(targetX, targetY, center.z + distance);
    camera.lookAt(targetX, targetY, center.z);
}

// ================== FACE CONTROL FUNCTIONS ==================

// "target" = where each expression should be (0 to 1).
// Every frame the face glides toward these values, so changes look smooth.
// Set one expression. Example: setExpression('happy', 1)
function setExpression(name, value = 1) {
    target[name] = value;
}

// Clear every face expression, then apply the chosen look.
// Uses your PRESETS if one exists, otherwise just turns that emotion fully on.
function showEmotion(name) {
    FACE_KEYS.forEach((e) => (target[e] = 0));
    const look = PRESETS[name] || { [name]: 1 };
    Object.assign(target, look);
    idleFaceActive = false;
    setProjectMood(name);
}

const projectMood = document.getElementById("project-mood");
const projectMoodRow = document.querySelector(".project-mood");

function setProjectMood(name) {
    const normalizedName = EMOTIONS.includes(name) ? name : "neutral";
    projectMood.textContent =
        normalizedName.charAt(0).toUpperCase() + normalizedName.slice(1);
    projectMoodRow.dataset.mood = normalizedName;
}

// Back to a neutral face
function resetFace() {
    FACE_KEYS.forEach((e) => (target[e] = 0));
    stopTalking();
}

// Show an emotion for a while, then go back. Example: flashEmotion('surprised', 1500)
function flashEmotion(name, ms = 1500) {
    showEmotion(name);
    setTimeout(() => showEmotion("neutral"), ms);
}

function playJealousTurnaway(seconds = 2.8) {
    stopTalking();
    showEmotion("angry");
    look("right");
    target.blink = 1;

    playAnimation(
        seconds,
        (w, t) => {
            const head = bone("head");
            if (head) {
                head.rotation.z = mix(0, -0.14, w);
                head.rotation.y = mix(0, 0.12, w);
                head.rotation.x = mix(0, 0.015, w);
            }
            const chest = bone("chest");
            if (chest) chest.rotation.z = mix(0, -0.025, w);
        },
        () => {
            target.blink = 0;
            look("center");
            showEmotion("sad");
        },
    );
}

function playForgiveness(seconds = 2.2) {
    stopTalking();
    look("center");
    showEmotion("relaxed");

    playAnimation(
        seconds,
        (w, t) => {
            const head = bone("head");
            if (head) {
                head.rotation.z = mix(0, Math.sin(t * 3) * 0.025, w);
                head.rotation.x = mix(0, -0.018, w);
            }
            const chest = bone("chest");
            if (chest) chest.rotation.z = mix(0, 0.02 * Math.sin(t * 2), w);
        },
        () => showEmotion("relaxed"),
    );
}

function playConversationReaction(emotion) {
    const reactions = {
        happy: { tilt: -0.035, nod: 0.025 },
        relaxed: { tilt: -0.025, nod: 0.018 },
        sad: { tilt: 0.03, nod: 0.012 },
        surprised: { tilt: -0.025, nod: -0.01 },
    };
    const reaction = reactions[emotion];
    if (!reaction || Math.random() > 0.65) return;

    playAnimation(
        1.5,
        (w, t) => {
            const head = bone("head");
            if (head) {
                const gesture = Math.sin((t / 1.5) * Math.PI);
                head.rotation.z += reaction.tilt * gesture * w;
                head.rotation.x += reaction.nod * gesture * w;
            }
            const chest = bone("chest");
            if (chest) chest.rotation.x += Math.sin(t * 2) * 0.003 * w;
        },
        () => {},
    );
}

const POINTER_FATIGUE_WINDOW_MS = 2600;
const POINTER_FATIGUE_MIN_DURATION_MS = 2000;

function isNearAvatarFace(event) {
    const avatarBounds = box.getBoundingClientRect();
    const faceLeft = avatarBounds.left + avatarBounds.width * 0.18;
    const faceRight = avatarBounds.left + avatarBounds.width * 0.82;
    const faceTop = avatarBounds.top;
    const faceBottom = avatarBounds.top + avatarBounds.height * 0.58;

    return (
        event.clientX >= faceLeft &&
        event.clientX <= faceRight &&
        event.clientY >= faceTop &&
        event.clientY <= faceBottom
    );
}

function playPointerFatigue(seconds = 3.8) {
    if (
        pointerFatigueTriggered ||
        pointerFatigueWarningCount >= 3
    ) return;

    pointerFatigueTriggered = true;
    pointerFatigueWarningCount++;

    const warningTexts = [
        "Honey, if you keep doing this, my eyes will be tired.",
        "Can you please stop that?",
        "Okay, you won. Happy now?",
    ];
    const warningText = warningTexts[pointerFatigueWarningCount - 1];

    stopTalking();
    showEmotion("angry");
    look("center");
    addMessage(
        "ai",
        warningText,
    );

    playAnimation(
        seconds,
        (w, t) => {
            const head = bone("head");
            if (head) {
                head.rotation.z = mix(0, -0.09, w);
                head.rotation.x = mix(0, 0.02, w);
            }

            target.blink = t > 0.35 && t < 1.05 ? 1 : 0;
            if (t > 1.25 && t < 2.3) {
                target.blink = Math.sin(t * 8) > 0.55 ? 1 : 0;
            }
        },
        () => {
            target.blink = 0;
            look("center");
            showEmotion("neutral");
            pointerSamples = [];
            if (pointerFatigueWarningCount < 3) {
                pointerFatigueResetTimer = setTimeout(() => {
                    pointerFatigueTriggered = false;
                }, 10000);
            }
        },
    );
}

// ---------- Talking (mouth moves open/closed) ----------
function startTalking() {
    talking = true;
    mouthTimer = 0;
}
function stopTalking() {
    talking = false;
    mouthTimer = 0;
    target.aa = target.ih = target.ou = target.ee = target.oh = 0;
}

// ---------- Blinking (automatic) ----------
let nextBlink = 3.2 + Math.random() * 3;
function blinkNow() {
    clearTimeout(blinkTimer);
    target.blink = 1;
    blinkTimer = setTimeout(() => {
        target.blink = 0;
        blinkTimer = null;
    }, 130 + Math.random() * 35);
}

// ---------- Looking around ----------
function look(direction) {
    const directions = {
        left: [-0.7, 0],
        right: [0.7, 0],
        up: [0, 0.7],
        down: [0, -0.7],
        center: [0, 0],
    };
    const [x, y] = directions[direction] || directions.center;
    gazeFocus.x = x;
    gazeFocus.y = y;
    pointerHeadTarget.x = -y * 0.02;
    pointerHeadTarget.y = x * 0.04;
    pointerHeadTarget.z = -x * 0.025;
    setGazeTarget(x + gazeShift.x, y + gazeShift.y);
}

function setGazeTarget(x, y) {
    gazeRayPoint.set(x, y, 0.5).unproject(camera);
    gazeDirection.copy(gazeRayPoint).sub(camera.position).normalize();
    desiredGazePosition
        .copy(camera.position)
        .addScaledVector(gazeDirection, 0.45);
}

function updateIdleGaze(t, dt) {
    if (t >= nextGazeShiftAt && gazeShiftEndAt === 0) {
        gazeShiftTarget.x = (Math.random() - 0.5) * 0.2;
        gazeShiftTarget.y = (Math.random() - 0.5) * 0.12;
        gazeShiftEndAt = t + 0.7 + Math.random() * 0.8;
    } else if (gazeShiftEndAt > 0 && t >= gazeShiftEndAt) {
        gazeShiftTarget.x = 0;
        gazeShiftTarget.y = 0;
        gazeShiftEndAt = 0;
        nextGazeShiftAt = t + 4 + Math.random() * 6;
    }

    const blend = Math.min(1, dt * 1.4);
    gazeShift.x += (gazeShiftTarget.x - gazeShift.x) * blend;
    gazeShift.y += (gazeShiftTarget.y - gazeShift.y) * blend;
    setGazeTarget(gazeFocus.x + gazeShift.x, gazeFocus.y + gazeShift.y);
}

function updateIdleExpression(t) {
    if (talking || projectMoodRow.dataset.mood !== "neutral") {
        if (idleFaceActive) {
            target.relaxed = 0;
            idleFaceActive = false;
        }
        idleFaceEndAt = 0;
        nextIdleFaceAt = t + 12 + Math.random() * 8;
        return;
    }

    if (idleFaceEndAt > 0 && t >= idleFaceEndAt) {
        target.relaxed = 0;
        idleFaceActive = false;
        idleFaceEndAt = 0;
        nextIdleFaceAt = t + 12 + Math.random() * 10;
    } else if (idleFaceEndAt === 0 && t >= nextIdleFaceAt) {
        target.relaxed = 0.08;
        idleFaceActive = true;
        idleFaceEndAt = t + 1.4 + Math.random() * 1.2;
    }
}

function lookAtPointer(event) {
    if (!renderer) return;
    const bounds = renderer.domElement.getBoundingClientRect();
    const x = ((event.clientX - bounds.left) / bounds.width) * 2 - 1;
    const y = 1 - ((event.clientY - bounds.top) / bounds.height) * 2;
    const horizontal = THREE.MathUtils.clamp(x, -1, 1);
    const vertical = THREE.MathUtils.clamp(y, -1, 1);
    gazeFocus.x = horizontal;
    gazeFocus.y = vertical;
    setGazeTarget(horizontal + gazeShift.x, vertical + gazeShift.y);

    pointerHeadTarget.x = -vertical * 0.022;
    pointerHeadTarget.y = horizontal * 0.045;
    pointerHeadTarget.z = -horizontal * 0.028;

    const now = performance.now();
    pointerSamples = pointerSamples.filter(
        (sample) => now - sample.time <= POINTER_FATIGUE_WINDOW_MS,
    );
    const previous = pointerSamples[pointerSamples.length - 1];
    pointerSamples.push({
        x: event.clientX,
        y: event.clientY,
        gazeX: horizontal,
        gazeY: vertical,
        time: now,
    });

    if (previous) {
        const distance = Math.hypot(
            event.clientX - previous.x,
            event.clientY - previous.y,
        );
        const gazeDistance = Math.hypot(
            horizontal - previous.gazeX,
            vertical - previous.gazeY,
        );
        pointerSamples[pointerSamples.length - 1].distance =
            (previous.distance || 0) + distance;
        pointerSamples[pointerSamples.length - 1].gazeDistance =
            (previous.gazeDistance || 0) + gazeDistance;
    }

    const latest = pointerSamples[pointerSamples.length - 1];
    const elapsed =
        pointerSamples.length > 1
            ? latest.time - pointerSamples[0].time
            : POINTER_FATIGUE_WINDOW_MS;
    const isFastAroundEyes =
        isNearAvatarFace(event) &&
        pointerSamples.length >= 18 &&
        elapsed >= POINTER_FATIGUE_MIN_DURATION_MS &&
        elapsed <= POINTER_FATIGUE_WINDOW_MS &&
        (latest.distance >= 1800 || latest.gazeDistance >= 2.8);

    if (
        isFastAroundEyes &&
        !pointerFatigueTriggered
    ) {
        playPointerFatigue();
    }
}

window.addEventListener("pointermove", lookAtPointer);
setGazeTarget(0, 0);
gazeTarget.position.copy(desiredGazePosition);

// ================== BODY ANIMATION ==================
// The model starts in a T-pose. REST is the pose she returns to (arms down).
// Rotations are in radians. Left/right = the CHARACTER's left/right
// (her left hand appears on the RIGHT side of your screen).
const REST = {
    leftUpperArm: { z: -1.2 },
    rightUpperArm: { z: 1.2 },
};
const BONES = [
    "hips",
    "spine",
    "chest",
    "upperChest",
    "neck",
    "head",
    "leftShoulder",
    "leftUpperArm",
    "leftLowerArm",
    "leftHand",
    "rightShoulder",
    "rightUpperArm",
    "rightLowerArm",
    "rightHand",
];

const bone = (name) =>
    vrm?.humanoid?.getNormalizedBoneNode(name) || null;

// Put every bone back to the rest pose (done every frame before an animation runs)
function applyRestPose() {
    BONES.forEach((name) => {
        const b = bone(name);
        if (!b) return;
        if (useNativeArmPose &&
            (name === "leftUpperArm" || name === "rightUpperArm")) {
            b.rotation.set(
                0,
                0,
                name === "leftUpperArm" ? 1.2 : -1.2,
            );
            return;
        }
        const r = REST[name] || {};
        b.rotation.set(r.x || 0, r.y || 0, r.z || 0);
    });
}

// Blend between rest value and animated value.  w = 0 -> rest, w = 1 -> full pose
const mix = (rest, pose, w) => rest + (pose - rest) * w;

// Play any animation:
//   duration = seconds
//   update(w, t) = your function, called every frame
//       w = strength 0..1 (fades in at the start, fades out at the end)
//       t = seconds since the animation started
function playAnimation(duration, update, onEnd) {
    activeAnim = { duration, update, onEnd, start: clock.elapsedTime };
}

function stopAvatarAnimations() {
    activeAnim = null;
    talking = false;
    mouthTimer = 0;
    clearTimeout(blinkTimer);
    blinkTimer = null;
    target.blink = 0;
    if (typeof visualTalkTimer !== "undefined") {
        clearTimeout(visualTalkTimer);
        visualTalkTimer = null;
    }
    if (typeof emotionTimer !== "undefined") {
        clearTimeout(emotionTimer);
        emotionTimer = null;
    }
    if (typeof pointerFatigueResetTimer !== "undefined") {
        clearTimeout(pointerFatigueResetTimer);
    }
    pointerHeadTarget.x = 0;
    pointerHeadTarget.y = 0;
    pointerHeadTarget.z = 0;
    pointerHeadOffset.x = 0;
    pointerHeadOffset.y = 0;
    pointerHeadOffset.z = 0;
    if (vrm) {
        applyRestPose();
        setGazeTarget(0, 0);
    }
}

function applyIdleMotion(t, dt) {
    if (t >= nextIdleLeanAt && idleLeanEndAt === 0) {
        idleLeanTarget = (Math.random() - 0.5) * 2;
        idleLeanEndAt = t + 1.8 + Math.random() * 1.7;
    } else if (idleLeanEndAt > 0 && t >= idleLeanEndAt) {
        idleLeanTarget = 0;
        idleLeanEndAt = 0;
        nextIdleLeanAt = t + 5 + Math.random() * 8;
    }

    idleLean += (idleLeanTarget - idleLean) * Math.min(1, dt * 0.55);
    const breath = Math.sin(t * 1.15) * (talking ? 0.014 : 0.011);

    const chest = bone("chest");
    if (chest) chest.rotation.x += breath;
    const upperChest = bone("upperChest");
    if (upperChest) upperChest.rotation.x += breath * 0.55;

    const leftShoulder = bone("leftShoulder");
    if (leftShoulder) leftShoulder.rotation.x += Math.sin(t * 1.15 + 0.2) * 0.006;
    const rightShoulder = bone("rightShoulder");
    if (rightShoulder) rightShoulder.rotation.x += Math.sin(t * 1.15 + 0.2) * 0.006;

    const spine = bone("spine");
    if (spine) spine.rotation.z += idleLean * 0.012;
    const head = bone("head");
    if (head) {
        head.rotation.z += Math.sin(t * 0.42) * 0.009 + idleLean * 0.01;
        head.rotation.x += Math.sin(t * 0.31 + 1) * 0.006;
    }
}

// Called every frame from the loop
function runAnimation(dt) {
    applyRestPose();
    const t = clock.elapsedTime;
    applyIdleMotion(t, dt);

    if (!activeAnim) return;

    const animationTime = t - activeAnim.start;
    const FADE = 0.5; // seconds to ease in/out
    const w = Math.min(
        1,
        animationTime / FADE,
        (activeAnim.duration - animationTime) / FADE,
    );
    activeAnim.update(Math.max(0, w), animationTime);

    if (animationTime >= activeAnim.duration) {
        const done = activeAnim.onEnd;
        activeAnim = null;
        if (done) done();
    }
}

// ---------- Wave hello with her RIGHT hand, relaxed ----------
function waveHello(seconds = 3.5) {
    showEmotion("relaxed");

    playAnimation(
        seconds,
        (w, t) => {
            bone("spine").rotation.z = mix(0, -Math.sin(t * 12) * 0.01, w);
            bone("chest").rotation.z = mix(0, -0.06, w);
            bone("head").rotation.z = mix(0, -0.08, w);

            // raise the RIGHT upper arm (rest is +1.2, so it goes to -0.7)
            bone("rightUpperArm").rotation.z = mix(1.2, -0.7, w);

            // bend the elbow so the hand points up, then swing it side to side
            const swing = Math.sin(t * 12) * 0.15;
            bone("rightLowerArm").rotation.z = mix(0, -(1.2 + swing), w);
        },
        () => showEmotion("neutral"),
    );
}

// Make these callable from the browser console or your own code
window.avatar = {
    setExpression,
    showEmotion,
    flashEmotion,
    resetFace,
    loadVrmModel,
    startTalking,
    stopTalking,
    speak,
    stopSpeaking,
    listVoices,
    resetChat,
    blinkNow,
    look,
    playJealousTurnaway,
    playForgiveness,
    playPointerFatigue,
    playAnimation,
    waveHello,
    bone,
    mix,
};

// ================== ANIMATION LOOP ==================
const MOUTH = ["aa", "ih", "ou", "ee", "oh"];
function estimateVisualTalkDuration(text) {
    return Math.min(15000, Math.max(1800, text.length * 65));
}

function startVisualTalking(text, emotion = "neutral") {
    showEmotion(emotion);
    if (!text) return;

    startTalking();
    const duration = estimateVisualTalkDuration(text);
    visualTalkTimer = setTimeout(() => {
        stopTalking();
        visualTalkTimer = null;
        emotionTimer = setTimeout(() => showEmotion("neutral"), 1200);
    }, duration);
}

function animate() {
    requestAnimationFrame(animate);
    const dt = Math.min(clock.getDelta(), 0.05);
    const t = clock.elapsedTime;

    if (vrm) {
        updateIdleGaze(t, dt);
        updateIdleExpression(t);
        gazeTarget.position.lerp(
            desiredGazePosition,
            Math.min(1, dt * 10),
        );

        // Blink at gently varied intervals.
        if (t > nextBlink) {
            blinkNow();
            nextBlink = t + 3.2 + Math.random() * 3.8;
        }

        // fake talking: every ~0.1s pick a random mouth shape
        if (talking) {
            mouthTimer -= dt;
            if (mouthTimer <= 0) {
                mouthTimer = 0.14 + Math.random() * 0.1;
                MOUTH.forEach((m) => (target[m] = 0));
                target[MOUTH[Math.floor(Math.random() * MOUTH.length)]] =
                    0.2 + Math.random() * 0.28;
            }
        }

        // glide every expression toward its target value
        for (const name in target) {
            const current = vrm.expressionManager.getValue(name) ?? 0;
            const isMouth = MOUTH.includes(name);
            const speed = name === "blink" ? 24 : isMouth ? 12 : 5.5;
            const next = current + (target[name] - current) * Math.min(1, dt * speed);
            vrm.expressionManager.setValue(name, next);
        }

        runAnimation(dt); // idle motion continues underneath one-shot gestures

        const head = bone("head");
        if (head) {
            const blend = Math.min(1, dt * 5);
            pointerHeadOffset.x += (pointerHeadTarget.x - pointerHeadOffset.x) * blend;
            pointerHeadOffset.y += (pointerHeadTarget.y - pointerHeadOffset.y) * blend;
            pointerHeadOffset.z += (pointerHeadTarget.z - pointerHeadOffset.z) * blend;
            head.rotation.x += pointerHeadOffset.x;
            head.rotation.y += pointerHeadOffset.y;
            head.rotation.z += pointerHeadOffset.z;
        }

        vrm.update(dt);
    }
    renderer.render(scene, camera);
}
if (renderer) animate();

// ================== TEXT TO SPEECH ==================
// Uses the browser's built-in voices (no extra install needed).
const FEMALE_HINTS = [
    "female", "aria", "jenny", "zira", "samantha", "karen", "tessa", "victoria",
    "fiona", "moira", "hazel", "susan", "libby", "sonia", "natasha", "emma",
    "google uk english female", "google us english",
];

let voice = null;

function pickVoice(language = "en") {
    const voices = speechSynthesis.getVoices();
    if (!voices.length) return;

    if (VOICE_NAME) {
        voice = voices.find((v) => v.name === VOICE_NAME) || null;
        if (voice) return;
    }

    const languagePrefix = { en: "en", ru: "ru", uz: "uz" }[language] || "en";
    const matching = voices.filter((v) =>
        v.lang.toLowerCase().startsWith(languagePrefix),
    );
    voice =
        matching.find((v) => FEMALE_HINTS.some((h) => v.name.toLowerCase().includes(h))) ||
        matching.find((v) => v.name.toLowerCase().includes("female")) ||
        matching[0] ||
        voices.find((v) => v.lang.toLowerCase().startsWith(languagePrefix)) ||
        null;
    return voice;
}

function listVoices() {
    const names = speechSynthesis.getVoices().map((v) => `${v.name} (${v.lang})`);
    console.table(names);
    return names;
}

if (ENABLE_VOICE && "speechSynthesis" in window) {
    pickVoice();
    speechSynthesis.onvoiceschanged = () => pickVoice(); // voices load late in some browsers
}

let speechId = 0; // changes whenever a new reply starts, so old callbacks can be ignored
let speechStartTimer = null;
let speechWarningShown = false;

function stopSpeaking() {
    speechId++;
    clearTimeout(emotionTimer);
    clearTimeout(speechStartTimer);
    clearTimeout(visualTalkTimer);
    visualTalkTimer = null;
    activeAnim = null;
    if (ENABLE_VOICE && "speechSynthesis" in window) speechSynthesis.cancel();
    stopTalking();
    if (vrm) {
        applyRestPose();
        look("center");
    }
}

function showSpeechWarning(error) {
    console.error("Speech playback failed", error);
    if (speechWarningShown) return;
    speechWarningShown = true;
    addMessage(
        "ai",
        "I couldn't play audio. Check that your browser has speech synthesis enabled and at least one voice available.",
        "error",
    );
}

function useMouthOnly(id, text, error) {
    if (id !== speechId) return;
    clearTimeout(speechStartTimer);
    showSpeechWarning(error);
    const fallbackId = ++speechId;
    if (ENABLE_VOICE && "speechSynthesis" in window) speechSynthesis.cancel();
    startTalking();
    setTimeout(() => {
        if (fallbackId !== speechId) return;
        stopTalking();
        emotionTimer = setTimeout(() => {
            if (fallbackId === speechId) showEmotion("neutral");
        }, 1200);
    }, Math.min(15000, Math.max(1200, text.length * 65)));
}

function speak(text = "", emotion = "neutral", language = "") {
    stopSpeaking();
    const id = speechId;
    if (!language) {
        language = /[а-яё]/i.test(text) ? "ru" : "en";
    }
    startVisualTalking(text, emotion);

    if (!ENABLE_VOICE || !("speechSynthesis" in window) || !text) {
        return;
    }

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = { en: "en-US", ru: "ru-RU", uz: "uz-UZ" }[language] || "en-US";
    utterance.voice = pickVoice(language);
    utterance.rate = 1;
    utterance.pitch = 1.05;
    utterance.onstart = () => {
        if (id === speechId) startTalking();
    };
    utterance.onend = () => {
        if (id !== speechId) return;
        stopTalking();
        emotionTimer = setTimeout(() => showEmotion("neutral"), 1200);
    };
    utterance.onerror = (event) => {
        if (id !== speechId) return;
        useMouthOnly(id, text, event.error);
    };

    clearTimeout(visualTalkTimer);
    speechSynthesis.cancel();
    speechSynthesis.speak(utterance);
}

// ================== CHAT ==================
const form = document.getElementById("prompt-form");
const promptEl = document.getElementById("prompt");
const sendBtn = document.getElementById("send");
const chatsEl = document.getElementById("chats");
const languageSelect = document.getElementById("language-select");
const personalityModeSelect = document.getElementById("personality-mode");
const personalityPicker = document.getElementById("personality-picker");
const personalityModeStatus = document.getElementById("personality-mode-status");
const personalityModeDescription = document.getElementById("personality-mode-description");
const storyModeToggle = document.getElementById("story-mode");
const storyModeStatus = document.getElementById("story-mode-status");
const storyModeDescription = document.getElementById("story-mode-description");
const matureModeToggle = document.getElementById("mature-mode");
const matureModeStatus = document.getElementById("mature-mode-status");
const matureModeDescription = document.getElementById("mature-mode-description");
const LANGUAGE_STORAGE_KEY = "mila-reply-language";
const PERSONALITY_MODE_STORAGE_KEY = "mila-personality-mode";
const STORY_MODE_STORAGE_KEY = "mila-story-mode";
const MATURE_MODE_STORAGE_KEY = "mila-mature-mode";
const savedLanguage = localStorage.getItem(LANGUAGE_STORAGE_KEY);
languageSelect.value = ["en", "ru", "uz"].includes(savedLanguage)
    ? savedLanguage
    : "en";
const savedPersonalityMode = localStorage.getItem(PERSONALITY_MODE_STORAGE_KEY);
personalityModeSelect.value = savedPersonalityMode === "yandere" ? "yandere" : "casual";
storyModeToggle.checked = localStorage.getItem(STORY_MODE_STORAGE_KEY) === "true";
matureModeToggle.checked = localStorage.getItem(MATURE_MODE_STORAGE_KEY) === "true";
let sending = false;
let pendingStoryStart = false;
let storyGeneration = 0;

function updatePromptLanguage() {
    const isRussian = languageSelect.value === "ru";
    const isUzbek = languageSelect.value === "uz";
    promptEl.placeholder = isRussian
        ? "Напишите сообщение…"
        : isUzbek
        ? "Xabar yozing..."
        : "Say something…";
    promptEl.setAttribute(
        "aria-label",
        isRussian ? "Сообщение" : isUzbek ? "Xabar" : "Message",
    );
    localStorage.setItem(LANGUAGE_STORAGE_KEY, languageSelect.value);
}
languageSelect.addEventListener("change", updatePromptLanguage);
updatePromptLanguage();

function updatePersonalityMode() {
    const isYandere = personalityModeSelect.value === "yandere";
    personalityPicker.dataset.mode = personalityModeSelect.value;
    personalityModeStatus.dataset.mode = personalityModeSelect.value;
    personalityModeStatus.textContent = isYandere ? "Yandere active" : "Casual active";
    personalityModeDescription.textContent = isYandere
        ? "More clingy, teasing, and playfully jealous."
        : "Sweet, affectionate, playful, and caring.";
    localStorage.setItem(PERSONALITY_MODE_STORAGE_KEY, personalityModeSelect.value);
}
personalityModeSelect.addEventListener("change", updatePersonalityMode);
updatePersonalityMode();

function updateStoryMode() {
    const enabled = storyModeToggle.checked;
    storyModeStatus.textContent = enabled ? "On" : "Off";
    storyModeStatus.dataset.mode = enabled ? "on" : "off";
    storyModeDescription.textContent = enabled
        ? "On. She'll add brief actions as the story continues."
        : "Off. She'll reply normally.";
    localStorage.setItem(STORY_MODE_STORAGE_KEY, String(enabled));
}

storyModeToggle.addEventListener("change", () => {
    updateStoryMode();
    storyGeneration += 1;
    if (storyModeToggle.checked) {
        if (sending) {
            pendingStoryStart = true;
        } else {
            startStoryScene();
        }
    } else {
        pendingStoryStart = false;
    }
});
updateStoryMode();

function updateMatureMode() {
    const enabled = matureModeToggle.checked;
    matureModeStatus.textContent = enabled ? "On" : "Off";
    matureModeStatus.dataset.mode = enabled ? "on" : "off";
    matureModeDescription.textContent = enabled
        ? "On. Suggestive flirting and sensual romance, without explicit content."
        : "Off. She’ll keep her usual romantic tone.";
    localStorage.setItem(MATURE_MODE_STORAGE_KEY, String(enabled));
}

matureModeToggle.addEventListener("change", updateMatureMode);
updateMatureMode();

// ================== CHARACTER LIBRARY ==================
const settingsModal = document.getElementById("settings-modal");
const settingsTrigger = document.getElementById("open-settings");
const settingsCloseButton = document.querySelector(".settings-close");
const characterLibraryGrid = document.getElementById("character-library-grid");
const characterImportModal = document.getElementById("character-import-modal");
const characterImportFile = document.getElementById("character-import-file");
const characterImportName = document.getElementById("character-import-name");
const characterImportConfirm = document.getElementById("character-import-confirm");
const MODEL_STORAGE_KEY = "mila-selected-vrm";
const modelDirectoryUrl = MODEL_FILE.slice(0, MODEL_FILE.lastIndexOf("/") + 1);
let characterLibrary = null;
let pendingImportFile = null;

function openSettingsPanel() {
    settingsModal.classList.add("open");
    settingsModal.setAttribute("aria-hidden", "false");
    settingsCloseButton.focus();
    loadCharacterLibrary(false);
}

function closeSettingsPanel() {
    settingsModal.classList.remove("open");
    settingsModal.setAttribute("aria-hidden", "true");
    settingsTrigger.focus();
}

settingsTrigger.addEventListener("click", openSettingsPanel);
document.querySelectorAll("[data-close-settings]").forEach((element) =>
    element.addEventListener("click", closeSettingsPanel),
);

document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (characterImportModal.classList.contains("open")) {
        closeImportDialog();
    } else if (settingsModal.classList.contains("open")) {
        closeSettingsPanel();
    }
});

function openImportDialog(file) {
    pendingImportFile = file;
    characterImportName.value = file.name.replace(/\.vrm$/i, "").replace(/[-_]+/g, " ");
    characterImportModal.classList.add("open");
    characterImportModal.setAttribute("aria-hidden", "false");
    setTimeout(() => {
        characterImportName.focus();
        characterImportName.select();
    }, 100);
}

function closeImportDialog() {
    pendingImportFile = null;
    characterImportModal.classList.remove("open");
    characterImportModal.setAttribute("aria-hidden", "true");
}

function escapeHtml(value) {
    const element = document.createElement("div");
    element.textContent = value;
    return element.innerHTML;
}

function renderCharacterLibrary(data) {
    characterLibrary = data;
    characterLibraryGrid.innerHTML = "";

    data.characters.forEach((character) => {
        const card = document.createElement("article");
        card.className = `character-card${character.active ? " active" : ""}`;
        const monogram = escapeHtml(
            (character.displayName || character.filename || "?").charAt(0),
        );
        card.innerHTML = `
            <div class="character-card-preview">
                <div class="character-card-monogram">${monogram}</div>
            </div>
            <div class="character-card-body">
                <div class="character-card-title-row">
                    <div class="character-card-name" title="${escapeHtml(character.displayName)}">${escapeHtml(character.displayName)}</div>
                    ${character.active ? '<span class="character-active-label">Active</span>' : ""}
                </div>
                <div class="character-card-format">${escapeHtml(character.format || "VRM")}</div>
                <div class="character-card-actions">
                    <button class="character-switch" type="button" data-character-action="switch" data-character-id="${escapeHtml(character.id)}" ${character.active ? "disabled" : ""}>
                        ${character.active ? "Selected" : "Switch"}
                    </button>
                    <button type="button" data-character-action="rename" data-character-id="${escapeHtml(character.id)}" title="Rename">✎</button>
                    ${character.id !== "mila" ? '<button class="character-remove" type="button" data-character-action="remove" data-character-id="' + escapeHtml(character.id) + '" title="Remove">×</button>' : ""}
                </div>
            </div>
        `;
        characterLibraryGrid.appendChild(card);
    });
}

async function loadCharacterLibrary(loadSelected = true) {
    try {
        const response = await fetch(CHARACTERS_URL);
        if (!response.ok) throw new Error("Could not load character library.");
        const data = await response.json();
        renderCharacterLibrary(data);

        const saved = localStorage.getItem(MODEL_STORAGE_KEY);
        const selected = data.characters.find((item) => item.filename === saved)
            || data.characters.find((item) => item.id === data.activeCharacterId)
            || data.characters.find((item) => item.filename === "character.vrm")
            || data.characters[0];

        if (selected && loadSelected) {
            if (selected.filename !== "character.vrm" || saved) {
                loadVrmModel(
                    modelDirectoryUrl + encodeURIComponent(selected.filename),
                    selected.filename,
                );
            }
            localStorage.setItem(MODEL_STORAGE_KEY, selected.filename);
            await fetch(`/characters/${encodeURIComponent(selected.id)}/activate`, {
                method: "POST",
            }).catch((error) => console.error(error));
            data.characters.forEach((item) => {
                item.active = item.id === selected.id;
            });
            data.activeCharacterId = selected.id;
            renderCharacterLibrary(data);
        }
    } catch (error) {
        console.error(error);
        characterLibraryGrid.innerHTML = '<div class="character-library-empty">Character library unavailable.</div>';
    }
}

async function switchCharacter(character) {
    if (!character) return;
    pointerFatigueWarningCount = 0;
    pointerFatigueTriggered = false;
    pointerSamples = [];
    localStorage.setItem(MODEL_STORAGE_KEY, character.filename);

    await fetch(`/characters/${encodeURIComponent(character.id)}/activate`, {
        method: "POST",
    }).catch((error) => console.error(error));

    loadVrmModel(
        modelDirectoryUrl + encodeURIComponent(character.filename),
        character.filename,
    );
    await loadCharacterLibrary(false);
    closeSettingsPanel();
}

document.querySelectorAll("[data-close-import]").forEach((element) =>
    element.addEventListener("click", closeImportDialog),
);

document.getElementById("add-character-button").addEventListener("click", () => {
    characterImportFile.value = "";
    characterImportFile.click();
});

characterImportFile.addEventListener("change", () => {
    const file = characterImportFile.files[0];
    if (file) openImportDialog(file);
});

characterImportConfirm.addEventListener("click", async () => {
    if (!pendingImportFile) return;
    const displayName = characterImportName.value.trim();
    if (!displayName) {
        characterImportName.focus();
        return;
    }

    const formData = new FormData();
    formData.append("model", pendingImportFile);
    formData.append("displayName", displayName);
    try {
        const response = await fetch(IMPORT_URL, {
            method: "POST",
            body: formData,
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Import failed.");
        closeImportDialog();
        await loadCharacterLibrary(false);
        await switchCharacter(data.character);
    } catch (error) {
        console.error(error);
        addMessage("ai", error.message || "Couldn't import the VRM model.", "error");
    }
});

characterLibraryGrid.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-character-action]");
    if (!button) return;
    const action = button.dataset.characterAction;
    const characterId = button.dataset.characterId;
    const character = characterLibrary?.characters.find((item) => item.id === characterId);
    if (!character) return;

    if (action === "switch") {
        await switchCharacter(character);
    } else if (action === "rename") {
        const displayName = window.prompt("Character display name", character.displayName);
        if (!displayName || !displayName.trim()) return;
        const response = await fetch(`/characters/${encodeURIComponent(characterId)}/rename`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ displayName: displayName.trim() }),
        });
        if (response.ok) await loadCharacterLibrary(false);
    } else if (action === "remove") {
        if (!window.confirm(`Remove ${character.displayName}?`)) return;
        const response = await fetch(`/characters/${encodeURIComponent(characterId)}`, {
            method: "DELETE",
        });
        if (response.ok) {
            const data = await response.json();
            await loadCharacterLibrary(false);
            if (character.active) {
                const fallback = characterLibrary?.characters.find((item) => item.id === data.activeCharacterId);
                if (fallback) await switchCharacter(fallback);
            }
        }
    }
});

function appendStoryContent(element, text) {
    const actionPattern = /\*([^*]+)\*/g;
    let cursor = 0;
    let match;
    while ((match = actionPattern.exec(text)) !== null) {
        if (match.index > cursor) {
            element.appendChild(
                document.createTextNode(text.slice(cursor, match.index)),
            );
        }
        const action = document.createElement("span");
        action.className = "msg-action-text";
        action.textContent = match[1];
        element.appendChild(action);
        cursor = actionPattern.lastIndex;
    }
    if (cursor === 0) {
        element.textContent = text;
    } else if (cursor < text.length) {
        element.appendChild(document.createTextNode(text.slice(cursor)));
    }
}

function stripStoryActions(text) {
    return text.replace(/\*[^*]+\*/g, " ").replace(/\s+/g, " ").trim();
}

// role is "user" or "ai". Text nodes keep replies safe from HTML injection.
function addMessage(role, text, extraClass = "", storyMode = false) {
    const el = document.createElement("div");
    el.className = `msg ${role} ${extraClass}`.trim();
    if (role === "ai" && storyMode) {
        appendStoryContent(el, text);
    } else {
        el.textContent = text;
    }
    chatsEl.appendChild(el);
    scrollChats();
    return el;
}

function displayAssistantReply(data) {
    addMessage("ai", data.reply, "", Boolean(data.rolePlayMode));
    const spokenReply = data.rolePlayMode
        ? stripStoryActions(data.reply)
        : data.reply;
    if (spokenReply) {
        speak(
            spokenReply,
            EMOTIONS.includes(data.emotion) ? data.emotion : "neutral",
            data.language,
        );
    } else {
        showEmotion(EMOTIONS.includes(data.emotion) ? data.emotion : "neutral");
    }
    if (data.action === "jealous_pout") {
        playJealousTurnaway();
    } else if (data.action === "forgive") {
        playForgiveness();
    } else {
        playConversationReaction(data.emotion);
    }
}

function addTyping() {
    const el = document.createElement("div");
    el.className = "msg ai typing";
    el.innerHTML = "<span></span><span></span><span></span>";
    chatsEl.appendChild(el);
    scrollChats();
    return el;
}

function scrollChats() {
    chatsEl.scrollTo({ top: chatsEl.scrollHeight, behavior: "smooth" });
}

// grow the textarea as you type; disable the send button when empty
function updatePrompt() {
    promptEl.style.height = "auto";
    promptEl.style.height = promptEl.scrollHeight + "px";
    sendBtn.disabled = sending || !promptEl.value.trim();
}
promptEl.addEventListener("input", updatePrompt);

// Enter = send, Shift+Enter = new line
promptEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        form.requestSubmit();
    }
});

form.addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage();
});

async function startStoryScene() {
    if (!storyModeToggle.checked || sending) return;

    sending = true;
    form.classList.add("sending");
    updatePrompt();
    const typing = addTyping();
    const generation = storyGeneration;

    try {
        const res = await fetch(CHAT_URL, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                message: "",
                language: languageSelect.value,
                personalityMode: personalityModeSelect.value,
                rolePlayMode: true,
                rolePlayStart: true,
                matureMode: matureModeToggle.checked,
            }),
        });
        const data = await res.json();
        typing.remove();
        if (!res.ok) throw new Error(data.error || "Couldn't start the story.");
        if (
            generation !== storyGeneration ||
            !storyModeToggle.checked
        ) {
            return;
        }
        displayAssistantReply(data);
    } catch (error) {
        console.error("Story scene request failed", error);
        typing.remove();
        if (
            generation === storyGeneration &&
            storyModeToggle.checked
        ) {
            addMessage("ai", error.message || "Couldn't start the story.", "error");
        }
    } finally {
        sending = false;
        form.classList.remove("sending");
        updatePrompt();
        if (pendingStoryStart && storyModeToggle.checked) {
            pendingStoryStart = false;
            startStoryScene();
        }
    }
}

// Send to Flask -> Ollama. Flask returns { reply, emotion }.
async function sendMessage() {
    const message = promptEl.value.trim();
    if (!message || sending) return;

    sending = true;
    stopSpeaking(); // interrupt her if she's still talking
    addMessage("user", message);
    promptEl.value = "";
    form.classList.add("sending");
    updatePrompt();

    look("center");
    const typing = addTyping();

    try {
        const res = await fetch(CHAT_URL, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                message,
                language: languageSelect.value,
                personalityMode: personalityModeSelect.value,
                rolePlayMode: storyModeToggle.checked,
                matureMode: matureModeToggle.checked,
            }),
        });
        const data = await res.json();
        typing.remove();
        look("center");

        if (!res.ok) throw new Error(data.error || "Something went wrong.");

        displayAssistantReply(data);
    } catch (err) {
        console.error("Chat request failed", err);
        typing.remove();
        look("center");
        addMessage("ai", err.message || "Couldn't reach the server.", "error");
    } finally {
        sending = false;
        form.classList.remove("sending");
        updatePrompt();
        promptEl.focus();
        if (pendingStoryStart && storyModeToggle.checked) {
            pendingStoryStart = false;
            startStoryScene();
        }
    }
}

// Restore the conversation after a page refresh
async function loadHistory() {
    try {
        const res = await fetch(HISTORY_URL);
        const data = await res.json();
        data.messages.forEach((m) =>
            addMessage(
                m.role === "user" ? "user" : "ai",
                m.content,
                "",
                Boolean(m.rolePlayMode),
            ),
        );
    } catch (err) {
        console.warn("Could not load history", err);
    }
}

// Clear the conversation (page and server memory). Call from console: avatar.resetChat()
async function resetChat() {
    stopSpeaking();
    showEmotion("neutral");
    chatsEl.innerHTML = "";
    await fetch(RESET_URL, { method: "POST" });
}

updatePrompt();
loadHistory();
loadCharacterLibrary();