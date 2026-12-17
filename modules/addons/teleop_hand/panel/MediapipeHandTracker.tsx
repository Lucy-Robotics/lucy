/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { HAND_CONNECTIONS, Hands, type Results, type Handedness } from "@mediapipe/hands";
import React, { useEffect, useMemo, useRef } from "react";
import Webcam from "react-webcam";
import { drawConnectors, drawLandmarks } from "@mediapipe/drawing_utils";
import { ControlMode, controlModeForRobotPackage, HANDS_MODEL_CONFIG, MEDIAPIPE_HANDS_URL } from "./MediaPipe.ts";
import { useActiveHardwareRos } from "@panel/contexts/ActiveHardwareRosContext.tsx";
import { toPixelSpace, type Point3D } from "./geometry.ts";
import { FINGER_JOINT_LIMITS, fingerFlex, THUMB_JOINT_LIMITS, type JointLimits } from "./fingerFlex.ts";
import { clawOpenness } from "./clawPinch.ts";

const UPDATE_HZ_S = 5;

function maxNumHandsFor(mode: ControlMode): number {
    return mode === ControlMode.Claw ? 1 : 2;
}

type FingerLandmarks = { names: string[], tip: number, dip: number, pip: number, mcp: number, limits: readonly JointLimits[] };

const FINGERS: readonly FingerLandmarks[] = [
    { names: ["i01.side.thumb_link_joint", "i02_side_ThumbMid_joint"], tip: 4, dip: 3, pip: 2, mcp: 1, limits: THUMB_JOINT_LIMITS },
    { names: ["i01.side.index_link_joint", "i02_side_indexPhal_joint"], tip: 8, dip: 7, pip: 6, mcp: 5, limits: FINGER_JOINT_LIMITS },
    { names: ["i01.side.majeure_link_joint", "i02_side_majeurePhal_joint"], tip: 12, dip: 11, pip: 10, mcp: 9, limits: FINGER_JOINT_LIMITS },
    { names: ["i01.side.ringFinger_link_joint", "i02_side_ringFingerPhal_joint"], tip: 16, dip: 15, pip: 14, mcp: 13, limits: FINGER_JOINT_LIMITS },
    { names: ["i01.side.pinky_link_joint", "i02_side_pinkyPhal_joint"], tip: 20, dip: 19, pip: 18, mcp: 17, limits: FINGER_JOINT_LIMITS },
];

interface MediapipeHandTrackerProps {
    width?: number;
    height?: number;
    moveRobotIndex: (x: number, jointName: string) => void;
    onAspectRatioChange?: (ratio: number) => void;
}

const MediapipeHandTracker: React.FC<MediapipeHandTrackerProps> = ({
    width,
    height,
    moveRobotIndex,
    onAspectRatioChange
}) => {
    const videoConstraints = useMemo(
        () => (width || height ? { width, height } : undefined),
        [width, height]
    );

    const webcamRef = useRef<Webcam>(null);
    const canvasRef = useRef<HTMLCanvasElement>(null);
    const reportedRatioRef = useRef<number | null>(null);
    const aspectRatioCallbackRef = useRef(onAspectRatioChange);
    aspectRatioCallbackRef.current = onAspectRatioChange;
    const handsRef = useRef<Hands | null>(null);

    const { serverRobotPackage } = useActiveHardwareRos();
    const controlMode = useMemo(
        () => controlModeForRobotPackage(serverRobotPackage),
        [serverRobotPackage],
    );
    const controlModeRef = useRef<ControlMode>(controlMode);
    controlModeRef.current = controlMode;

    const onResults = (results: Results) => {
        if (!webcamRef.current?.video || !canvasRef.current) return;

        const videoWidth = webcamRef.current.video.videoWidth;
        const videoHeight = webcamRef.current.video.videoHeight;
        if (canvasRef.current.width !== videoWidth || canvasRef.current.height !== videoHeight) {
            canvasRef.current.width = videoWidth;
            canvasRef.current.height = videoHeight;
        }

        if (videoWidth && videoHeight) {
            const ratio = videoWidth / videoHeight;
            if (reportedRatioRef.current !== ratio) {
                reportedRatioRef.current = ratio;
                aspectRatioCallbackRef.current?.(ratio);
            }
        }

        const ctx = canvasRef.current.getContext("2d");
        if (!ctx) return;

        ctx.save();
        ctx.clearRect(0, 0, videoWidth, videoHeight);

        if (results.multiHandLandmarks) {
            for (const landmarks of results.multiHandLandmarks) {
                drawConnectors(ctx, landmarks, HAND_CONNECTIONS, {
                    color: "#00FF00",
                    lineWidth: 4,
                });
                drawLandmarks(ctx, landmarks, { color: "#FF0000", lineWidth: 2 });
            }
        }

        const pixelHands = (results.multiHandLandmarks ?? []).map((hand) => toPixelSpace(hand, videoWidth, videoHeight));
        processHands(pixelHands, results.multiHandedness);

        ctx.restore();
    };

    function processHands(hands: Point3D[][], handedness: Handedness[]) {
        if (hands.length === 0) return;

        if (controlModeRef.current === ControlMode.Claw) {
            moveRobotIndex(clawOpenness(hands[0]), "Jaw");
            return;
        }

        hands.forEach((hand, handIndex) => {
            const side = handedness[handIndex]?.label === "Left" ? "leftHand" : "rightHand";
            for (const finger of FINGERS) {
                const flex = fingerFlex({
                    tip: hand[finger.tip],
                    dip: hand[finger.dip],
                    pip: hand[finger.pip],
                    mcp: hand[finger.mcp],
                    wrist: hand[0],
                }, finger.limits);
                finger.names.forEach((name) => moveRobotIndex(flex, name.replace("side", side)));
            }
        });
    }

    useEffect(() => {
        let cancelled = false;
        let frameRequest = 0;
        let lastFrameTime = -1;
        const minSendIntervalMs = 1000 / UPDATE_HZ_S;
        let lastSendTime = -Infinity;
        let pendingSend: Promise<void> = Promise.resolve();

        const hands = new Hands({
            locateFile: (file) => `${MEDIAPIPE_HANDS_URL}${file}`,
        });
        handsRef.current = hands;
        hands.setOptions({
            ...HANDS_MODEL_CONFIG,
            maxNumHands: maxNumHandsFor(controlModeRef.current),
        });
        hands.onResults(onResults);

        const pump = () => {
            if (cancelled) { return; }

            const video = webcamRef.current?.video;
            const now = performance.now();
            const hasNewFrame =
                video &&
                video.readyState === 4 &&
                !video.paused &&
                video.currentTime !== lastFrameTime;

            if (!hasNewFrame || now - lastSendTime < minSendIntervalMs) {
                frameRequest = requestAnimationFrame(pump);
                return;
            }

            lastSendTime = now;
            lastFrameTime = video.currentTime;
            pendingSend = hands.send({ image: video }).catch(() => undefined);
            pendingSend.then(() => {
                if (!cancelled) { frameRequest = requestAnimationFrame(pump); }
            });
        };

        frameRequest = requestAnimationFrame(pump);

        return () => {
            cancelled = true;
            cancelAnimationFrame(frameRequest);
            handsRef.current = null;
            // Let any in-flight send() settle before tearing down the WASM module.
            pendingSend.then(() => hands.close()).catch(() => undefined);
        };

    }, []);

    // A robot package swap changes how many hands the tracker needs.
    useEffect(() => {
        handsRef.current?.setOptions({
            ...HANDS_MODEL_CONFIG,
            maxNumHands: maxNumHandsFor(controlMode),
        });
    }, [controlMode]);

    return (
        <div style={{ position: "relative", width: "100%", height: "100%" }}>
            <Webcam
                ref={webcamRef}
                audio={false}
                mirrored={true}
                videoConstraints={videoConstraints}
                onUserMedia={(m) => { console.log(m) }}
                onUserMediaError={(e) => { console.error(e) }}
                style={{
                    position: "absolute",
                    inset: 0,
                    textAlign: "center",
                    zIndex: 0,
                    width: width ?? "100%",
                    height: height ?? "100%",
                    objectFit: "contain",
                }}
            />

            <canvas
                ref={canvasRef}
                style={{
                    position: "absolute",
                    inset: 0,
                    textAlign: "center",
                    zIndex: 1,
                    width: width ?? "100%",
                    height: height ?? "100%",
                    objectFit: "contain",
                }}
            />
        </div>
    )
}

export default MediapipeHandTracker;
