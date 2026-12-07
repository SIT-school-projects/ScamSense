// Minimal property-test helper: seeded PRNG, generators and forAll().
// No dependencies. No shrinking, so default sizes stay small.
//
// A generator is a function (r) => value, where r() returns a float in [0, 1).
// Replay a failure with: PROP_SEED=<seed> npm test

import { AssertionError } from "node:assert";

// mulberry32: small, fast, deterministic 32-bit PRNG.
export function rng(seed) {
  let a = seed >>> 0;
  return function next() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function defaultSeed() {
  const env = process.env.PROP_SEED;
  if (env !== undefined && env !== "" && Number.isFinite(Number(env))) {
    return Number(env) >>> 0;
  }
  return Date.now() >>> 0;
}

// Integer in [min, max], inclusive.
export const int = (min, max) => (r) => min + Math.floor(r() * (max - min + 1));

export const bool = (r) => r() < 0.5;

export const oneOf = (...values) => (r) => values[Math.floor(r() * values.length)];

const DEFAULT_ALPHABET =
  "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-./\\@:?#%&=\t\n\u0000\u00e9";

export const string = ({ minLen = 0, maxLen = 40, alphabet = DEFAULT_ALPHABET } = {}) => (r) => {
  const chars = Array.from(alphabet);
  const len = int(minLen, maxLen)(r);
  let out = "";
  for (let i = 0; i < len; i++) out += chars[Math.floor(r() * chars.length)];
  return out;
};

export const arrayOf = (gen, { minLen = 0, maxLen = 8 } = {}) => (r) => {
  const len = int(minLen, maxLen)(r);
  const out = [];
  for (let i = 0; i < len; i++) out.push(gen(r));
  return out;
};

// record({a: gen, b: gen}) -> {a: value, b: value}
export const record = (shape) => (r) => {
  const out = {};
  for (const [key, gen] of Object.entries(shape)) out[key] = gen(r);
  return out;
};

// null about a quarter of the time, otherwise a value from gen.
export const nullable = (gen) => (r) => (r() < 0.25 ? null : gen(r));

// Array of n distinct positive integer ids, in random order.
// n may be a number or a generator for the length.
export const uniqueIds = (n = int(0, 8)) => (r) => {
  const count = typeof n === "function" ? n(r) : n;
  const ids = new Set();
  while (ids.size < count) ids.add(1 + Math.floor(r() * 100000));
  return [...ids];
};

// Runs predicate on `runs` generated inputs. The predicate fails when it
// returns false or throws. Throws an AssertionError on the first failure.
export function forAll(gen, predicate, { runs = 100, seed = defaultSeed() } = {}) {
  const r = rng(seed);
  for (let run = 1; run <= runs; run++) {
    const input = gen(r);
    let ok;
    let cause;
    try {
      ok = predicate(input);
    } catch (err) {
      ok = false;
      cause = err;
    }
    if (ok === false) {
      let shown;
      try {
        shown = JSON.stringify(input);
      } catch {
        shown = String(input);
      }
      const reason = cause ? `\nError: ${cause.message}` : "";
      throw new AssertionError({
        message:
          `Property failed (seed ${seed}, run ${run} of ${runs}).\n` +
          `Input: ${shown}${reason}\n` +
          `Replay with PROP_SEED=${seed}`,
      });
    }
  }
}
