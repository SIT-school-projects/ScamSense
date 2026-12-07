import { test } from "node:test";
import assert from "node:assert/strict";
import { rng, int, string, arrayOf, uniqueIds, forAll } from "./prop.js";

test("the same seed gives the same sequence", () => {
  const a = rng(42);
  const b = rng(42);
  const seqA = Array.from({ length: 20 }, () => a());
  const seqB = Array.from({ length: 20 }, () => b());
  assert.deepEqual(seqA, seqB);
  assert.ok(seqA.every((x) => x >= 0 && x < 1));

  const gen = arrayOf(string());
  assert.deepEqual(gen(rng(7)), gen(rng(7)));
});

test("an always-false property throws with seed, run and input", () => {
  assert.throws(
    () => forAll(int(0, 9), () => false, { seed: 123 }),
    (err) =>
      err instanceof assert.AssertionError &&
      err.message.includes("seed 123") &&
      err.message.includes("run 1") &&
      /Input: \d/.test(err.message),
  );
});

test("a throwing predicate counts as a failure", () => {
  assert.throws(() =>
    forAll(int(0, 9), () => {
      throw new Error("boom");
    }),
  );
});

test("uniqueIds returns distinct ids of the requested length", () => {
  forAll(uniqueIds(5), (ids) => ids.length === 5 && new Set(ids).size === 5);
});
