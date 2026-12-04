import "@testing-library/jest-dom/vitest";
globalThis.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
// Tests never touch the real network; space weather falls back to "offline".
globalThis.fetch = () => Promise.reject(new Error("network disabled in tests"));
