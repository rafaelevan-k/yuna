import { describe, expect, it } from "vitest";
import { cleanWeights, isBridge, limbOf, withoutBridges } from "../limbs.js";

describe("limbOf", () => {
  it("groups humanoid bones into limbs", () => {
    expect(limbOf("leftUpperLeg")).toBe("Lleg");
    expect(limbOf("rightToes")).toBe("Rleg");
    expect(limbOf("rightUpperArm")).toBe("Rarm");
    expect(limbOf("rightLowerArm")).toBe("Rhand");
    expect(limbOf("leftIndexProximal")).toBe("Lhand");
    expect(limbOf("hips")).toBeNull();
    expect(limbOf(undefined)).toBeNull();
  });
});

describe("isBridge", () => {
  it("cuts left leg joined to right leg", () => {
    expect(isBridge("Lleg", "Rleg", "Rleg")).toBe(true);
  });
  it("cuts a hand joined to the body or skirt", () => {
    expect(isBridge("Rhand", null, null)).toBe(true);
    expect(isBridge("Lhand", "Lleg", "Lhand")).toBe(true);
  });
  it("keeps natural joints: hip, elbow, shoulder", () => {
    expect(isBridge("Lleg", null, null)).toBe(false);
    expect(isBridge("Rhand", "Rarm", "Rarm")).toBe(false);
    expect(isBridge("Rarm", null, null)).toBe(false);
  });
});

describe("cleanWeights", () => {
  it("drops the other foot's pull and renormalizes", () => {
    expect(cleanWeights([0.6, 0.3, 0.1, 0], ["Rleg", "Lleg", "Rleg", null])).toEqual([0.6 / 0.7, 0, 0.1 / 0.7, 0]);
  });
  it("drops a hand's pull on the skirt", () => {
    expect(cleanWeights([0.8, 0.2, 0, 0], [null, "Rhand", null, null])).toEqual([1, 0, 0, 0]);
  });
  it("leaves natural blends alone", () => {
    expect(cleanWeights([0.5, 0.5, 0, 0], ["Lleg", null, null, null])).toBeNull();
    expect(cleanWeights([0.5, 0.5, 0, 0], ["Rarm", "Rhand", null, null])).toBeNull();
  });
});

describe("withoutBridges", () => {
  it("drops only the bridging triangles", () => {
    const groups = ["Lleg", "Lleg", "Rleg", null];
    expect(withoutBridges([0, 1, 3, 0, 1, 2], groups)).toEqual([0, 1, 3]);
  });
  it("returns null when nothing changes", () => {
    expect(withoutBridges([0, 1, 2], [null, null, "Lleg"])).toBeNull();
  });
});
