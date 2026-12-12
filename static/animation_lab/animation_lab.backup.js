
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";

// --------------------------------------------------
// DOM
// --------------------------------------------------

const preview = document.getElementById("preview");
const loading = document.getElementById("loading");
const status = document.getElementById("status");
const statusDot = document.getElementById("statusDot");

const boneSelect = document.getElementById("boneSelect");

const sliders = {
    x: document.getElementById("rotationX"),
    y: document.getElementById("rotationY"),
    z: document.getElementById("rotationZ")
};

const outputs = {
    x: document.getElementById("valueX"),
    y: document.getElementById("valueY"),
    z: document.getElementById("valueZ")
};

const resetBoneButton = document.getElementById("resetBone");
const resetAllButton = document.getElementById("resetAll");
const savePoseButton = document.getElementById("savePose");
const loadPoseButton = document.getElementById("loadPoseButton");
const loadPoseInput = document.getElementById("loadPoseInput");

const boneCount = document.getElementById("boneCount");
const selectedBoneInfo = document.getElementById("selectedBoneInfo");

// --------------------------------------------------
// THREE.JS VARIABLES
// --------------------------------------------------

let scene;
let camera;
let renderer;
let controls;
let clock;

let vrm = null;
let selectedBoneName = null;

// Each bone stores its original rotation and manual offsets.
const boneData = new Map();

const DEG_TO_RAD = Math.PI / 180;
const RAD_TO_DEG = 180 / Math.PI;

// Standard VRM humanoid bone names.
const HUMANOID_BONES = [
    "hips",
    "spine",
    "chest",
    "upperChest",
    "neck",
    "head",
    "jaw",

    "leftEye",
    "rightEye",

    "leftShoulder",
    "leftUpperArm",
    "leftLowerArm",
    "leftHand",

    "rightShoulder",
    "rightUpperArm",
    "rightLowerArm",
    "rightHand",

    "leftUpperLeg",
    "leftLowerLeg",
    "leftFoot",
    "leftToes",

    "rightUpperLeg",
    "rightLowerLeg",
    "rightFoot",
    "rightToes",

    "leftThumbMetacarpal",
    "leftThumbProximal",
    "leftThumbDistal",

    "leftIndexProximal",
    "leftIndexIntermediate",
    "leftIndexDistal",

    "leftMiddleProximal",
    "leftMiddleIntermediate",
    "leftMiddleDistal",

    "leftRingProximal",
    "leftRingIntermediate",
    "leftRingDistal",

    "leftLittleProximal",
    "leftLittleIntermediate",
    "leftLittleDistal",

    "rightThumbMetacarpal",
    "rightThumbProximal",
    "rightThumbDistal",

    "rightIndexProximal",
    "rightIndexIntermediate",
    "rightIndexDistal",

    "rightMiddleProximal",
    "rightMiddleIntermediate",
    "rightMiddleDistal",

    "rightRingProximal",
    "rightRingIntermediate",
    "rightRingDistal",

    "rightLittleProximal",
    "rightLittleIntermediate",
    "rightLittleDistal"
];

// --------------------------------------------------
// INITIALIZE 3D SCENE
// --------------------------------------------------

function initializeScene() {
    scene = new THREE.Scene();
    scene.background = new THREE.Color(0x20202c);

    camera = new THREE.PerspectiveCamera(
        35,
        preview.clientWidth / preview.clientHeight,
        0.1,
        100
    );

    camera.position.set(0, 1.5, 3);

    renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: false
    });

    renderer.setPixelRatio(
        Math.min(window.devicePixelRatio || 1, 2)
    );

    renderer.setSize(
        preview.clientWidth,
        preview.clientHeight
    );

    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1;

    preview.appendChild(renderer.domElement);

    controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.07;
    controls.target.set(0, 0.9, 0);
    controls.minDistance = 0.5;
    controls.maxDistance = 10;
    controls.update();

    // Soft general lighting.
    const ambient = new THREE.HemisphereLight(
        0xffffff,
        0x555066,
        2
    );

    scene.add(ambient);

    const keyLight = new THREE.DirectionalLight(0xffffff, 2.5);
    keyLight.position.set(2, 4, 3);
    scene.add(keyLight);

    const fillLight = new THREE.DirectionalLight(0xb7a5ff, 1.2);
    fillLight.position.set(-3, 2, -2);
    scene.add(fillLight);

    // Floor grid for visual reference.
    const grid = new THREE.GridHelper(10, 20, 0x666078, 0x383746);
    grid.position.y = 0;
    scene.add(grid);

    clock = new THREE.Clock();

    window.addEventListener("resize", resizeScene);

    // Keep the renderer fitted to the preview area.
    const resizeObserver = new ResizeObserver(resizeScene);
    resizeObserver.observe(preview);

    animate();
}

// --------------------------------------------------
// LOAD VRM CHARACTER
// --------------------------------------------------

function loadCharacter() {
    setStatus("Loading Mila's VRM model...", "loading");

    const loader = new GLTFLoader();

    loader.register((parser) => {
        return new VRMLoaderPlugin(parser);
    });

const modelUrl = new URL(
    "../models/22NU4HV7TY56UFI00Y1XTKRLE.vrm",
    import.meta.url
).href;

    loader.load(
        modelUrl,

        (gltf) => {
            vrm = gltf.userData.vrm;

            if (!vrm) {
                throw new Error("No VRM data found in the model.");
            }

            // Handle older VRM 0.x models.
            VRMUtils.rotateVRM0(vrm);

            vrm.scene.traverse((object) => {
                object.frustumCulled = false;
            });

            scene.add(vrm.scene);

            // Center the model and place its feet at ground level.
            const bounds = new THREE.Box3().setFromObject(vrm.scene);
            const size = bounds.getSize(new THREE.Vector3());
            const center = bounds.getCenter(new THREE.Vector3());

            vrm.scene.position.x -= center.x;
            vrm.scene.position.z -= center.z;
            vrm.scene.position.y -= bounds.min.y;

            // Frame the character in the camera.
            const height = Math.max(size.y, 1);
            const targetHeight = height * 0.5;

            controls.target.set(0, targetHeight, 0);

            camera.position.set(
                0,
                targetHeight + height * 0.12,
                height * 2.5
            );

            camera.near = 0.01;
            camera.far = height * 20;
            camera.updateProjectionMatrix();

            controls.update();

            discoverBones();

            loading.style.display = "none";

            setStatus("Mila loaded successfully.", "ready");

            console.log("VRM loaded:", vrm);
            console.log("Available bones:", [...boneData.keys()]);
        },

        (progress) => {
            if (progress.total > 0) {
                const percent = Math.round(
                    (progress.loaded / progress.total) * 100
                );

                loading.textContent = `Loading Mila... ${percent}%`;
            }
        },

        (error) => {
            console.error("VRM loading error:", error);

            loading.textContent =
                "Could not load character.vrm. Check the browser console.";

            setStatus("Failed to load the VRM model.", "error");
        }
    );
}

// --------------------------------------------------
// DISCOVER HUMANOID BONES
// --------------------------------------------------

function discoverBones() {
    boneData.clear();
    boneSelect.innerHTML = "";

    HUMANOID_BONES.forEach((name) => {
        const node = vrm.humanoid.getNormalizedBoneNode(name);

        if (!node) return;

        boneData.set(name, {
            node,
            baseRotation: node.rotation.clone(),
            offset: {
                x: 0,
                y: 0,
                z: 0
            }
        });

        const option = document.createElement("option");
        option.value = name;
        option.textContent = name;

        boneSelect.appendChild(option);
    });

    const names = [...boneData.keys()];

    boneCount.textContent = `Bones detected: ${names.length}`;

    if (names.length === 0) {
        selectedBoneInfo.textContent = "No humanoid bones detected.";
        setStatus("The model has no detected humanoid bones.", "error");
        return;
    }

    boneSelect.disabled = false;
    sliders.x.disabled = false;
    sliders.y.disabled = false;
    sliders.z.disabled = false;

    resetBoneButton.disabled = false;
    resetAllButton.disabled = false;
    savePoseButton.disabled = false;

    boneSelect.value = names.includes("head")
        ? "head"
        : names[0];

    selectBone(boneSelect.value);
}

// --------------------------------------------------
// BONE ROTATION
// --------------------------------------------------

function selectBone(name) {
    const data = boneData.get(name);

    if (!data) return;

    selectedBoneName = name;

    sliders.x.value = data.offset.x;
    sliders.y.value = data.offset.y;
    sliders.z.value = data.offset.z;

    updateOutputs();

    selectedBoneInfo.textContent = `Selected bone: ${name}`;
}

function updateOutputs() {
    outputs.x.value = `${sliders.x.value}°`;
    outputs.y.value = `${sliders.y.value}°`;
    outputs.z.value = `${sliders.z.value}°`;
}

function applyBoneRotation(name) {
    const data = boneData.get(name);

    if (!data) return;

    const { node, baseRotation, offset } = data;

    // Add manual rotation to the original bone rotation.
    node.rotation.set(
        baseRotation.x + offset.x * DEG_TO_RAD,
        baseRotation.y + offset.y * DEG_TO_RAD,
        baseRotation.z + offset.z * DEG_TO_RAD,
        baseRotation.order
    );
}

function updateSelectedBone() {
    if (!selectedBoneName) return;

    const data = boneData.get(selectedBoneName);

    if (!data) return;

    data.offset.x = Number(sliders.x.value);
    data.offset.y = Number(sliders.y.value);
    data.offset.z = Number(sliders.z.value);

    updateOutputs();
    applyBoneRotation(selectedBoneName);
}

// --------------------------------------------------
// RESET FUNCTIONS
// --------------------------------------------------

function resetSelectedBone() {
    if (!selectedBoneName) return;

    const data = boneData.get(selectedBoneName);

    if (!data) return;

    data.offset = {
        x: 0,
        y: 0,
        z: 0
    };

    sliders.x.value = 0;
    sliders.y.value = 0;
    sliders.z.value = 0;

    updateOutputs();
    applyBoneRotation(selectedBoneName);
}

function resetAllBones() {
    for (const [name, data] of boneData) {
        data.offset = {
            x: 0,
            y: 0,
            z: 0
        };

        applyBoneRotation(name);
    }

    if (selectedBoneName) {
        selectBone(selectedBoneName);
    }
}

// --------------------------------------------------
// SAVE POSE AS JSON
// --------------------------------------------------

function savePose() {
    const pose = {
        format: "AURA_VRM_POSE",
        version: 1,
        character: "character.vrm",
        bones: {}
    };

    for (const [name, data] of boneData) {
        pose.bones[name] = {
            x: data.offset.x,
            y: data.offset.y,
            z: data.offset.z
        };
    }

    const blob = new Blob(
        [JSON.stringify(pose, null, 4)],
        { type: "application/json" }
    );

    const url = URL.createObjectURL(blob);

    const link = document.createElement("a");
    link.href = url;
    link.download = "aura_pose.json";

    link.click();

    URL.revokeObjectURL(url);
}

// --------------------------------------------------
// LOAD POSE FROM JSON
// --------------------------------------------------

async function loadPose(file) {
    if (!file) return;

    try {
        const text = await file.text();
        const pose = JSON.parse(text);

        if (
            pose.format !== "AURA_VRM_POSE" ||
            !pose.bones ||
            typeof pose.bones !== "object"
        ) {
            throw new Error("This is not a valid AURA pose file.");
        }

        for (const [name, rotation] of Object.entries(pose.bones)) {
            const data = boneData.get(name);

            if (!data || !rotation) continue;

            data.offset.x = Number(rotation.x) || 0;
            data.offset.y = Number(rotation.y) || 0;
            data.offset.z = Number(rotation.z) || 0;

            applyBoneRotation(name);
        }

        if (selectedBoneName) {
            selectBone(selectedBoneName);
        }

        setStatus("Pose loaded successfully.", "ready");

    } catch (error) {
        console.error("Pose import error:", error);
        setStatus(`Could not load pose: ${error.message}`, "error");
    }
}

// --------------------------------------------------
// STATUS
// --------------------------------------------------

function setStatus(message, state) {
    status.textContent = message;

    statusDot.className = "status-dot";

    if (state === "ready") {
        statusDot.classList.add("ready");
    } else if (state === "error") {
        statusDot.classList.add("error");
    }
}

// --------------------------------------------------
// RESIZE
// --------------------------------------------------

function resizeScene() {
    if (!renderer || !camera) return;

    const width = preview.clientWidth;
    const height = preview.clientHeight;

    if (!width || !height) return;

    camera.aspect = width / height;
    camera.updateProjectionMatrix();

    renderer.setSize(width, height);
}

// --------------------------------------------------
// RENDER LOOP
// --------------------------------------------------

function animate() {
    requestAnimationFrame(animate);

    const delta = clock.getDelta();

    if (controls) {
        controls.update();
    }

    if (vrm) {
        vrm.update(delta);
    }

    renderer.render(scene, camera);
}

// --------------------------------------------------
// EVENT LISTENERS
// --------------------------------------------------

boneSelect.addEventListener("change", () => {
    selectBone(boneSelect.value);
});

Object.values(sliders).forEach((slider) => {
    slider.addEventListener("input", updateSelectedBone);
});

resetBoneButton.addEventListener("click", resetSelectedBone);
resetAllButton.addEventListener("click", resetAllBones);

savePoseButton.addEventListener("click", savePose);

loadPoseButton.addEventListener("click", () => {
    loadPoseInput.click();
});

loadPoseInput.addEventListener("change", (event) => {
    const file = event.target.files[0];

    loadPose(file);

    event.target.value = "";
});

// --------------------------------------------------
// START
// --------------------------------------------------

try {
    initializeScene();
    loadCharacter();
} catch (error) {
    console.error("Animation Lab initialization error:", error);

    loading.textContent = "Could not initialize the 3D editor.";
    setStatus(error.message, "error");
}
